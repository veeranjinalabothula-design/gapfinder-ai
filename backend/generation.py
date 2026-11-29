import json
import os
import re

from backend.rag_engine import citation


class GenerationError(Exception):
    pass


def generation_mode() -> str:
    return "gemini-grounded" if os.getenv("GEMINI_API_KEY", "").strip() else "local-grounded"


def _generate_json(prompt: str):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    try:
        from google import genai
    except ImportError as error:
        raise GenerationError("Gemini is configured but its SDK is not installed. Install requirements.txt.") from error

    try:
        client = genai.Client(api_key=api_key)
        result = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
            config={"response_mime_type": "application/json"},
        )
        text = (result.text or "").strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
        return json.loads(text)
    except ValueError as error:
        raise GenerationError("Gemini returned an invalid response. Please retry.") from error
    except Exception as error:
        raise GenerationError("Gemini could not complete the request. Check the API key and try again.") from error


def _generate_text(prompt: str):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None

    try:
        from google import genai
    except ImportError as error:
        raise GenerationError("Gemini is configured but its SDK is not installed. Install requirements.txt.") from error

    try:
        client = genai.Client(api_key=api_key)
        result = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=prompt,
        )
        text = (result.text or "").strip()
        if not text:
            raise GenerationError("Gemini returned an empty tutor response. Please retry.")
        return text
    except GenerationError:
        raise
    except Exception as error:
        raise GenerationError("Gemini could not complete the request. Check the API key and try again.") from error


def generate_quiz_item(topic: str, source: dict, question_type: str):
    """Generation stage receives only a retrieved source excerpt and its citation."""
    type_instructions = (
        'Create a multiple-choice question. Return "options" as exactly four distinct strings, and '
        '"expected_answer" as the exact correct option string.'
        if question_type == "multiple_choice"
        else 'Create a short-answer question. Return "expected_answer" as a concise model answer.'
    )
    prompt = f"""
You create grounded diagnostic questions for a student.
Use ONLY the evidence below; do not use prior knowledge or add facts.
Make one concise, specific {question_type.replace("_", " ")} question about {topic}.
{type_instructions}
Return only JSON with keys "prompt", "expected_answer", "explanation"
{', and "options"' if question_type == "multiple_choice" else ""}.
The expected answer must be supported by this evidence.

Citation: {source["citation"]}
Evidence:
{source["content"][:1800]}
""".strip()
    result = _generate_json(prompt)
    if result is None:
        return None
    if not isinstance(result, dict):
        raise GenerationError("Gemini returned an invalid quiz question. Please retry.")
    if not all(isinstance(result.get(key), str) and result[key].strip() for key in ("prompt", "expected_answer", "explanation")):
        raise GenerationError("Gemini returned an incomplete quiz question. Please retry.")
    item = {key: result[key].strip() for key in ("prompt", "expected_answer", "explanation")}
    if question_type == "multiple_choice":
        options = result.get("options")
        if (
            not isinstance(options, list)
            or len(options) != 4
            or any(not isinstance(option, str) or not option.strip() for option in options)
            or len({option.strip().casefold() for option in options}) != 4
            or item["expected_answer"].casefold() not in {option.strip().casefold() for option in options}
        ):
            raise GenerationError("Gemini returned invalid multiple-choice options. Please retry.")
        item["options"] = [option.strip() for option in options]
    return item


def evaluate_with_gemini(question: str, answer: str, evidence: str):
    prompt = f"""
Evaluate a student's short answer using ONLY the evidence below.
Be generous with equivalent wording, but mark it correct only if the answer
contains the central idea in the evidence. Return only JSON with a boolean
"correct" and a concise, supportive "explanation".

Question: {question}
Student answer: {answer}
Evidence:
{evidence}
""".strip()
    result = _generate_json(prompt)
    if result is None:
        return None
    if not isinstance(result.get("correct"), bool) or not isinstance(result.get("explanation"), str):
        raise GenerationError("Gemini returned an incomplete evaluation. Please retry.")
    return result["correct"], result["explanation"].strip()


def generate_tutor_answer(question: str, sources: list[dict]):
    context = "\n\n".join(
        f"[Source: {citation(source)}]\n{source['content'][:1800]}"
        for source in sources
    )
    prompt = f"""
Answer the student's question using ONLY the retrieved context below.
Do not use outside knowledge. If the context does not answer the question,
say that the uploaded material does not cover it. Be clear and concise.
Do not invent or alter citations; citations are attached by the application.

Student question: {question}

Retrieved context:
{context}
""".strip()
    return _generate_text(prompt)
