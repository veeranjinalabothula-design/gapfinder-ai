import re
from collections import defaultdict

from backend.database import get_connection
from backend.generation import evaluate_with_gemini, generate_quiz_item
from backend.rag_engine import citation, retrieve, terms


def make_questions(user_id: int, topics: list[dict]) -> list[dict]:
    questions = []
    for topic in topics:
        sources = retrieve(user_id, topic["name"], top_k=2)
        if not sources:
            continue
        source = sources[0]
        sentences = re.split(r"(?<=[.!?])\s+", source["content"].replace("\n", " "))
        sentence = next((s.strip() for s in sentences if len(terms(s)) >= 8), "")
        if not sentence:
            sentence = source["content"][:260].strip()
        if not sentence:
            continue
        cited_source = {**source, "citation": citation(source)}
        question_type = "multiple_choice" if len(questions) % 2 == 1 else "short_answer"
        generated = generate_quiz_item(topic["name"], cited_source, question_type)
        questions.append(
            {
                "id": f"q{len(questions) + 1}",
                "topic": topic["name"],
                "prompt": generated["prompt"] if generated else f"Explain the key idea from your {topic['name']} material in your own words.",
                "question_type": question_type if generated else "short_answer",
                "options": generated.get("options", []) if generated else [],
                "expected_answer": generated["expected_answer"] if generated else sentence[:500],
                "evidence": source["content"][:900],
                "explanation": generated["explanation"] if generated else "",
                "citation": cited_source["citation"],
                "source_type": source["doc_type"],
            }
        )
    return questions


def evaluate_answer(answer: str, evidence: str, question: str = "") -> tuple[bool, str]:
    generated_result = evaluate_with_gemini(question, answer, evidence)
    if generated_result:
        return generated_result
    answer_terms = set(terms(answer))
    evidence_terms = set(terms(evidence))
    if not answer_terms:
        return False, "No answer was provided. Review the cited passage and try to explain its main idea."
    overlap = len(answer_terms & evidence_terms)
    ratio = overlap / max(1, min(len(answer_terms), 8))
    correct = overlap >= 2 and ratio >= 0.35
    if correct:
        return True, "Your answer includes key ideas from the cited material. Compare it with the source to refine the details."
    return False, "Your answer missed key ideas in the cited material. Review the passage and include its main terms and relationships."


def build_gap_report(user_id: int) -> list[dict]:
    with get_connection() as connection:
        topics = connection.execute(
            "SELECT name, exam_frequency FROM topics WHERE user_id = ? ORDER BY name",
            (user_id,),
        ).fetchall()
        results = connection.execute(
            """
            SELECT a.topic_name, a.correct
            FROM answers a JOIN attempts t ON t.id = a.attempt_id
            WHERE t.user_id = ?
            """,
            (user_id,),
        ).fetchall()

    scores = defaultdict(lambda: [0, 0])
    for result in results:
        scores[result["topic_name"]][0] += result["correct"]
        scores[result["topic_name"]][1] += 1

    report = []
    for topic in topics:
        name, frequency = topic["name"], topic["exam_frequency"]
        correct, total = scores[name]
        accuracy = correct / total if total else 0
        status = "Weak" if total == 0 or accuracy < 0.5 else "Medium" if accuracy < 0.8 else "Strong"
        reason = (
            f"No diagnostic answers yet. This topic appears in {frequency} past-paper question(s)."
            if total == 0
            else f"{correct} of {total} answers correct; {frequency} past-paper question(s) matched to this topic."
        )
        report.append(
            {
                "topic": name,
                "accuracy": round(accuracy * 100),
                "status": status,
                "attempted": total,
                "correct": correct,
                "exam_frequency": frequency,
                "reason": reason,
                "priority": round((1 - accuracy) * (1 + frequency * 0.2), 2),
            }
        )
    return sorted(report, key=lambda item: (-item["priority"], item["topic"]))


def build_plan(gap_report: list[dict], days: int, hours_per_day: float) -> list[dict]:
    active_topics = [topic for topic in gap_report if topic["status"] != "Strong"]
    if not active_topics:
        active_topics = gap_report[:]
    if not active_topics:
        return []

    total_minutes = int(days * hours_per_day * 60)
    sessions = []
    for day in range(1, days + 1):
        day_minutes = min(int(hours_per_day * 60), total_minutes - (day - 1) * int(hours_per_day * 60))
        if day_minutes <= 0:
            break
        topic = active_topics[(day - 1) % len(active_topics)]
        sessions.append(
            {
                "day": day,
                "topic": topic["topic"],
                "minutes": day_minutes,
                "focus": "Review the cited material, write a short explanation, then retest."
                if topic["status"] != "Strong"
                else "Briefly revisit and retain this mastered topic.",
                "status": topic["status"],
            }
        )
    return sessions
