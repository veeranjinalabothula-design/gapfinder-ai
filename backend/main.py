import json
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

from backend.database import UPLOAD_DIR, get_connection, initialize_database
from backend.diagnostic import build_gap_report, build_plan, evaluate_answer, make_questions
from backend.generation import GenerationError, generate_tutor_answer, generation_mode
from backend.ingestion import ALLOWED_EXTENSIONS, extract_pages, split_pages
from backend.models import LoginRequest, PlanRequest, QuizSubmission, TutorRequest
from backend.passwords import hash_password, verify_password
from backend.rag_engine import RetrievalError, citation, retrieve
from backend.seed_demo import seed_demo


@asynccontextmanager
async def lifespan(application):
    initialize_database()
    seed_demo()
    yield


app = FastAPI(title="GapFinder AI", version="1.0.0", lifespan=lifespan)
allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def current_user(authorization: Optional[str] = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Please sign in to continue.")
    token = authorization[7:].strip()
    with get_connection() as connection:
        user = connection.execute(
            """
            SELECT u.id, u.email, u.name FROM users u
            JOIN sessions s ON s.user_id = u.id WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
    if not user:
        raise HTTPException(status_code=401, detail="Your session expired. Please sign in again.")
    return dict(user)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": "GapFinder AI",
        "generation_mode": generation_mode(),
        "retrieval_mode": "gemini-embeddings" if generation_mode() == "gemini-grounded" else "local-keyword",
    }


@app.post("/api/login")
def login(payload: LoginRequest):
    with get_connection() as connection:
        user = connection.execute(
            "SELECT id, email, name, password_hash FROM users WHERE lower(email) = lower(?)",
            (payload.email.strip(),),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=401, detail="Email or password is incorrect.")
        password_matches, legacy_hash = verify_password(payload.password, user["password_hash"])
        if not password_matches:
            raise HTTPException(status_code=401, detail="Email or password is incorrect.")
        if legacy_hash:
            connection.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(payload.password), user["id"]),
            )
        token = secrets.token_urlsafe(32)
        connection.execute("INSERT INTO sessions(token, user_id) VALUES (?, ?)", (token, user["id"]))
    return {"token": token, "user": {"id": user["id"], "email": user["email"], "name": user["name"]}}


@app.post("/api/logout")
def logout(user: dict = Depends(current_user), authorization: Optional[str] = Header(default=None)):
    token = authorization[7:].strip()
    with get_connection() as connection:
        connection.execute("DELETE FROM sessions WHERE token = ?", (token,))
    return {"ok": True}


@app.get("/api/overview")
def overview(user: dict = Depends(current_user)):
    with get_connection() as connection:
        documents = connection.execute(
            "SELECT id, filename, doc_type, uploaded_at FROM documents WHERE user_id = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()
        attempts = connection.execute(
            "SELECT id, score, total, created_at FROM attempts WHERE user_id = ? ORDER BY id",
            (user["id"],),
        ).fetchall()
        topic_count = connection.execute("SELECT COUNT(*) FROM topics WHERE user_id = ?", (user["id"],)).fetchone()[0]
        chunk_count = connection.execute("SELECT COUNT(*) FROM chunks WHERE user_id = ?", (user["id"],)).fetchone()[0]
        plan = connection.execute("SELECT days_available, hours_per_day FROM plans WHERE user_id = ?", (user["id"],)).fetchone()
    return {
        "documents": [dict(row) for row in documents],
        "attempts": [dict(row) for row in attempts],
        "topic_count": topic_count,
        "chunk_count": chunk_count,
        "plan_settings": dict(plan) if plan else {"days_available": 5, "hours_per_day": 2},
        "gaps": build_gap_report(user["id"]),
        "generation_mode": generation_mode(),
    }


@app.get("/api/topics")
def topics(user: dict = Depends(current_user)):
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT name, exam_frequency FROM topics WHERE user_id = ? ORDER BY name",
            (user["id"],),
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/materials")
async def upload_material(
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    user: dict = Depends(current_user),
):
    doc_type = doc_type.strip().lower()
    if doc_type not in {"syllabus", "notes", "past_paper"}:
        raise HTTPException(status_code=422, detail="Choose syllabus, notes, or past paper as the material type.")
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Upload a PDF or TXT file.")
    if not filename:
        raise HTTPException(status_code=422, detail="The uploaded file must have a name.")

    stored_path = UPLOAD_DIR / f"{secrets.token_hex(8)}{suffix}"
    try:
        content = await file.read(15 * 1024 * 1024 + 1)
        if len(content) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Files must be 15 MB or smaller.")
        stored_path.write_bytes(content)
        chunks = split_pages(extract_pages(stored_path))
        if not chunks:
            raise HTTPException(status_code=422, detail="No readable text was found in this file.")
        with get_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO documents(user_id, filename, doc_type) VALUES (?, ?, ?)",
                (user["id"], filename, doc_type),
            )
            document_id = cursor.lastrowid
            connection.executemany(
                """
                INSERT INTO chunks(document_id, user_id, content, page_number, section_heading)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (document_id, user["id"], chunk["content"], chunk["page_number"], chunk["section_heading"])
                    for chunk in chunks
                ],
            )
        rebuild_topic_map(user["id"])
        return {"message": "Material added and indexed.", "filename": filename, "chunks": len(chunks)}
    except HTTPException:
        raise
    except (OSError, ValueError, RuntimeError) as error:
        raise HTTPException(status_code=422, detail=f"Could not read this file: {error}") from error
    finally:
        await file.close()
        if stored_path.exists():
            stored_path.unlink()


def rebuild_topic_map(user_id: int):
    with get_connection() as connection:
        syllabus_rows = connection.execute(
            """
            SELECT c.content FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.user_id = ? AND d.doc_type = 'syllabus'
            """,
            (user_id,),
        ).fetchall()
        paper_rows = connection.execute(
            """
            SELECT c.content FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.user_id = ? AND d.doc_type = 'past_paper'
            """,
            (user_id,),
        ).fetchall()
        if syllabus_rows:
            candidates = []
            seen = set()
            for row in syllabus_rows:
                for raw_line in row["content"].splitlines():
                    line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw_line).strip()
                    line = re.sub(r"^#{1,6}\s*", "", line)
                    normalized = line.lower().strip(" .:-")
                    is_document_heading = normalized in {"syllabus", "contents", "course contents", "topics", "table of contents"} or normalized.endswith(" syllabus")
                    if 3 <= len(line) <= 100 and len(line.split()) <= 12 and line.lower() not in seen:
                        if not line.endswith(":") and not is_document_heading:
                            candidates.append(line)
                            seen.add(line.lower())
            if candidates:
                connection.execute("DELETE FROM topics WHERE user_id = ?", (user_id,))
                connection.executemany(
                    "INSERT OR IGNORE INTO topics(user_id, name) VALUES (?, ?)",
                    [(user_id, topic) for topic in candidates],
                )
        topics_rows = connection.execute("SELECT id, name FROM topics WHERE user_id = ?", (user_id,)).fetchall()
        paper_text = " ".join(row["content"] for row in paper_rows).lower()
        for topic in topics_rows:
            frequency = len(re.findall(r"(?<!\w)" + re.escape(topic["name"].lower()) + r"(?!\w)", paper_text)) if paper_text else 0
            connection.execute("UPDATE topics SET exam_frequency = ? WHERE id = ?", (frequency, topic["id"]))


@app.post("/api/quiz")
def create_quiz(user: dict = Depends(current_user)):
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT name, exam_frequency FROM topics WHERE user_id = ? ORDER BY name",
            (user["id"],),
        ).fetchall()
    try:
        questions = make_questions(user["id"], [dict(row) for row in rows])
    except GenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except RetrievalError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if not questions:
        raise HTTPException(status_code=409, detail="Add study notes with readable text before starting a quiz.")
    quiz_id = secrets.token_urlsafe(12)
    with get_connection() as connection:
        connection.execute(
            "INSERT INTO quizzes(id, user_id, questions_json) VALUES (?, ?, ?)",
            (quiz_id, user["id"], json.dumps(questions)),
        )
    safe_questions = [
        {
            key: question[key]
            for key in ("id", "topic", "prompt", "question_type", "options", "citation", "source_type")
        }
        for question in questions
    ]
    return {"quiz_id": quiz_id, "questions": safe_questions}


@app.post("/api/quiz/submit")
def submit_quiz(payload: QuizSubmission, user: dict = Depends(current_user)):
    if not payload.answers:
        raise HTTPException(status_code=422, detail="Answer at least one question before submitting.")
    with get_connection() as connection:
        quiz_row = connection.execute(
            "SELECT questions_json FROM quizzes WHERE id = ? AND user_id = ?",
            (payload.quiz_id, user["id"]),
        ).fetchone()
    if not quiz_row:
        raise HTTPException(status_code=422, detail="This quiz has expired. Generate a new quiz.")
    questions_by_id = {question["id"]: question for question in json.loads(quiz_row["questions_json"])}
    if set(payload.answers) != set(questions_by_id):
        raise HTTPException(status_code=422, detail="Answer every question in this quiz before submitting.")
    if any(len(answer) > 5000 for answer in payload.answers.values()):
        raise HTTPException(status_code=422, detail="Each answer must be 5,000 characters or fewer.")

    evaluated = []
    for question_id, answer in payload.answers.items():
        question = questions_by_id.get(question_id)
        if not question:
            raise HTTPException(status_code=422, detail="This quiz has expired. Generate a new quiz.")
        if question["question_type"] == "multiple_choice":
            correct = answer == question["expected_answer"]
            explanation = question["explanation"]
            if not correct:
                explanation = f"{explanation} The correct answer is: {question['expected_answer']}"
        else:
            try:
                correct, explanation = evaluate_answer(
                    answer,
                    question["expected_answer"],
                    question["prompt"],
                )
            except GenerationError as error:
                raise HTTPException(status_code=502, detail=str(error)) from error
        evaluated.append(
            {
                "topic": question["topic"],
                "correct": correct,
                "question": question["prompt"],
                "answer": answer,
                "explanation": explanation,
                "evidence": question["evidence"],
                "correct_answer": question["expected_answer"],
                "citation": question["citation"],
            }
        )
    score = sum(result["correct"] for result in evaluated)
    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO attempts(user_id, score, total) VALUES (?, ?, ?)",
            (user["id"], score, len(evaluated)),
        )
        attempt_id = cursor.lastrowid
        connection.executemany(
            "INSERT INTO answers(attempt_id, topic_name, correct, question) VALUES (?, ?, ?, ?)",
            [
                (attempt_id, item["topic"], int(item["correct"]), item["question"])
                for item in evaluated
            ],
        )
        connection.execute("DELETE FROM quizzes WHERE id = ?", (payload.quiz_id,))
    return {
        "attempt_id": attempt_id,
        "score": score,
        "total": len(evaluated),
        "feedback": evaluated,
        "gaps": build_gap_report(user["id"]),
    }


@app.get("/api/gaps")
def gaps(user: dict = Depends(current_user)):
    return build_gap_report(user["id"])


@app.post("/api/plan")
def save_plan(payload: PlanRequest, user: dict = Depends(current_user)):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO plans(user_id, days_available, hours_per_day, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                days_available = excluded.days_available,
                hours_per_day = excluded.hours_per_day,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user["id"], payload.days_available, payload.hours_per_day),
        )
    return {"sessions": build_plan(build_gap_report(user["id"]), payload.days_available, payload.hours_per_day)}


@app.get("/api/plan")
def get_plan(user: dict = Depends(current_user)):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT days_available, hours_per_day FROM plans WHERE user_id = ?",
            (user["id"],),
        ).fetchone()
    settings = dict(row) if row else {"days_available": 5, "hours_per_day": 2}
    return {
        **settings,
        "sessions": build_plan(
            build_gap_report(user["id"]), settings["days_available"], settings["hours_per_day"]
        ),
    }


@app.post("/api/tutor")
def tutor(payload: TutorRequest, user: dict = Depends(current_user)):
    query = " ".join(part for part in [payload.topic, payload.question] if part)
    try:
        sources = retrieve(user["id"], query, top_k=3)
    except RetrievalError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if not sources:
        return {
            "answer": "I couldn't find relevant information in your uploaded study notes. Add material covering this topic, then try again.",
            "citations": [],
        }
    excerpts = [
        {"citation": citation(source), "text": source["content"][:700]}
        for source in sources
    ]
    try:
        answer = generate_tutor_answer(query, sources)
    except GenerationError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except RetrievalError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {
        "answer": answer or "Here is what your uploaded material says:\n\n"
        + "\n\n".join(f"{item['text']}" for item in excerpts),
        "citations": [item["citation"] for item in excerpts],
        "mode": generation_mode(),
    }
