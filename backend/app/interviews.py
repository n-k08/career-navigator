from pydantic import BaseModel, Field
from sqlalchemy import select

from . import models as m
from .llm import structured
from .services import owned, profile_data, remember, serialize

BANK = {
    "Python": [
        (
            "When would you choose a generator over a list? Describe the tradeoffs.",
            ["lazy", "memory", "iteration"],
            "Python",
        ),
        ("How would you handle errors and test an API client?", ["exception", "timeout", "test"], "Python"),
        (
            "Explain mutable default arguments and a safe alternative.",
            ["shared", "none", "mutable"],
            "Python",
        ),
    ],
    "SQL": [
        (
            "Compare INNER JOIN and LEFT JOIN. What happens when there is no matching row?",
            ["match", "null", "left"],
            "SQL",
        ),
        ("How do indexes improve queries, and when can they hurt?", ["read", "write", "index"], "SQL"),
        (
            "How would you safely update two related records together?",
            ["transaction", "commit", "rollback"],
            "SQL",
        ),
    ],
    "Machine Learning": [
        (
            "How would you detect and reduce overfitting?",
            ["train", "validation", "regularization"],
            "Machine Learning",
        ),
        (
            "How do you evaluate a classifier on imbalanced data?",
            ["precision", "recall", "f1"],
            "Machine Learning",
        ),
        (
            "What is data leakage? Give an example and a prevention strategy.",
            ["test", "training", "split"],
            "Machine Learning",
        ),
    ],
    "Data Science": [
        (
            "How would you investigate missing data before building a model?",
            ["missing", "bias", "distribution"],
            "Statistics",
        ),
        (
            "Explain the difference between correlation and causation.",
            ["confound", "experiment", "relationship"],
            "Statistics",
        ),
        (
            "How would you communicate uncertainty to a stakeholder?",
            ["interval", "assumption", "risk"],
            "Communication",
        ),
    ],
    "DevOps": [
        ("How would you roll back an unsuccessful deployment?", ["version", "health", "rollback"], "CI/CD"),
        (
            "What makes a container different from a virtual machine?",
            ["kernel", "isolation", "image"],
            "Docker",
        ),
        (
            "How would you keep secrets out of source control and images?",
            ["secret", "environment", "access"],
            "Docker",
        ),
    ],
    "DSA": [
        (
            "Compare a hash map lookup with searching a sorted array.",
            ["hash", "log", "collision"],
            "Data Structures",
        ),
        (
            "When would breadth-first search be preferable to depth-first search?",
            ["queue", "shortest", "graph"],
            "Algorithms",
        ),
        ("Explain how to detect a cycle in a linked list.", ["slow", "fast", "pointer"], "Algorithms"),
    ],
    "Programming fundamentals": [
        (
            "Compare a value and a reference, with an example.",
            ["copy", "reference", "mutation"],
            "Data Structures",
        ),
        ("What makes a function easy to test?", ["input", "output", "side effect"], "Testing"),
        (
            "Explain the tradeoff between time and space complexity.",
            ["memory", "time", "complexity"],
            "Algorithms",
        ),
    ],
    "Behavioral": [
        (
            "Tell me about a disagreement in a team. How did you resolve it?",
            ["situation", "action", "result"],
            "Collaboration",
        ),
        ("Describe a failure and what changed afterward.", ["learn", "action", "result"], "Problem Solving"),
        (
            "How did you explain a complex topic to someone new to it?",
            ["audience", "example", "feedback"],
            "Communication",
        ),
    ],
    "HR": [
        ("Why does this target role interest you?", ["role", "experience", "learn"], "Communication"),
        (
            "Describe your strengths using a specific example.",
            ["example", "action", "result"],
            "Communication",
        ),
        (
            "What would you like to improve over the next six months?",
            ["goal", "plan", "measure"],
            "Problem Solving",
        ),
    ],
    "Technical": [
        (
            "Design a reliable API endpoint for uploading a resume.",
            ["validation", "storage", "authentication"],
            "REST APIs",
        ),
        ("How would you test and debug an intermittent failure?", ["reproduce", "log", "test"], "Testing"),
        (
            "What tradeoffs would you consider when choosing a database?",
            ["query", "consistency", "scale"],
            "SQL",
        ),
    ],
}


class Evaluation(BaseModel):
    technical_correctness: int = Field(ge=0, le=100)
    conceptual_understanding: int = Field(ge=0, le=100)
    relevance: int = Field(ge=0, le=100)
    clarity: int = Field(ge=0, le=100)
    completeness: int = Field(ge=0, le=100)
    practical_reasoning: int = Field(ge=0, le=100)
    feedback: str = Field(max_length=3000)


def start_interview(db, user_id, body):
    session = m.InterviewSession(user_id=user_id, **body.model_dump())
    db.add(session)
    db.flush()
    questions = list(BANK[body.category])
    profile = profile_data(db, user_id)
    if profile["projects"]:
        questions.append(
            (
                f"Discuss this project from your profile: {profile['projects'][0][:450]}. What did you build, test, and learn?",
                ["design", "test", "learn"],
                "Project evidence",
            )
        )
    for i, (question, concepts, skill) in enumerate(questions):
        suffix = (
            " Include failure modes and justify alternatives."
            if body.difficulty == "Advanced"
            else " Start with a simple example."
            if body.difficulty == "Beginner"
            else ""
        )
        db.add(
            m.InterviewQuestion(
                user_id=user_id,
                session_id=session.id,
                position=i,
                question=f"For a {body.role} role: {question}{suffix}",
                concepts=concepts,
                skill=skill,
            )
        )
    db.flush()
    return interview_data(db, user_id, session.id)


def interview_data(db, user_id, session_id):
    session = owned(db, m.InterviewSession, session_id, user_id)
    questions = []
    for question in db.scalars(
        select(m.InterviewQuestion)
        .where(m.InterviewQuestion.session_id == session.id, m.InterviewQuestion.user_id == user_id)
        .order_by(m.InterviewQuestion.position)
    ):
        answer = db.scalar(
            select(m.InterviewAnswer).where(
                m.InterviewAnswer.user_id == user_id, m.InterviewAnswer.question_id == question.id
            )
        )
        feedback = (
            db.scalar(
                select(m.InterviewFeedback).where(
                    m.InterviewFeedback.user_id == user_id, m.InterviewFeedback.answer_id == answer.id
                )
            )
            if answer
            else None
        )
        questions.append(
            {
                **serialize(question),
                "answer": serialize(answer) if answer else None,
                "feedback": serialize(feedback) if feedback else None,
            }
        )
    return {**serialize(session), "questions": questions}


def evaluate_answer(question, answer):
    words = answer.split()
    found = [c for c in question.concepts if c in answer.lower()]
    coverage = round(100 * len(found) / len(question.concepts)) if question.concepts else 0
    scores = {
        "technical_correctness": coverage,
        "conceptual_understanding": coverage,
        "relevance": coverage,
        "clarity": min(100, len(words) * 3),
        "completeness": round((coverage + min(100, len(words) * 2)) / 2),
        "practical_reasoning": 70
        if any(x in answer.lower() for x in ["example", "because", "tradeoff", "tested"])
        else 20,
    }
    missing = [c for c in question.concepts if c not in found]
    feedback = f"Local keyword-based practice rubric. Concept mentions: {', '.join(found) or 'none'}. Revisit: {', '.join(missing) or 'justify your tradeoffs'}. Include a specific example and a test. Keyword mentions cannot establish technical correctness."
    model, inference = structured(
        "Evaluate the answer against the question using six subjective practice dimensions. Be specific about errors and uncertainty. Do not predict hiring outcomes.",
        {"question": question.question, "concepts": question.concepts, "answer": answer},
        Evaluation,
    )
    if model:
        scores = model.model_dump(exclude={"feedback"})
        feedback = model.feedback
    return {
        "dimensions": scores,
        "score": round(sum(scores.values()) / len(scores)),
        "method": inference["mode"],
        "inference": inference,
        "concepts_mentioned": found,
        "concepts_to_review": missing,
        "disclaimer": "Subjective practice feedback, not an objective assessment or hiring prediction.",
    }, feedback


def answer_question(db, user_id, session_id, body):
    session = owned(db, m.InterviewSession, session_id, user_id)
    if session.status != "active":
        from fastapi import HTTPException

        raise HTTPException(409, "This interview has already been completed")
    question = owned(db, m.InterviewQuestion, body.question_id, user_id)
    if question.session_id != session_id:
        from fastapi import HTTPException

        raise HTTPException(404, "Question not found in this interview")
    answer = db.scalar(
        select(m.InterviewAnswer).where(
            m.InterviewAnswer.user_id == user_id, m.InterviewAnswer.question_id == question.id
        )
    )
    if not answer:
        answer = m.InterviewAnswer(user_id=user_id, question_id=question.id, answer=body.answer)
        db.add(answer)
        db.flush()
    else:
        answer.answer = body.answer
    rubric, feedback = evaluate_answer(question, body.answer)
    record = db.scalar(
        select(m.InterviewFeedback).where(
            m.InterviewFeedback.user_id == user_id, m.InterviewFeedback.answer_id == answer.id
        )
    )
    if not record:
        record = m.InterviewFeedback(user_id=user_id, answer_id=answer.id, rubric=rubric, feedback=feedback)
        db.add(record)
    else:
        record.rubric, record.feedback = rubric, feedback
    count = db.scalar(
        select(m.InterviewQuestion)
        .where(m.InterviewQuestion.session_id == session_id)
        .with_only_columns(__import__("sqlalchemy").func.count())
    )
    # At most one follow-up per session. It responds to actual omitted concepts.
    if rubric["concepts_to_review"] and count < 5:
        existing = db.scalar(
            select(m.InterviewQuestion).where(
                m.InterviewQuestion.session_id == session_id, m.InterviewQuestion.skill == "Follow-up"
            )
        )
        if not existing:
            concept = rubric["concepts_to_review"][0]
            db.add(
                m.InterviewQuestion(
                    user_id=user_id,
                    session_id=session_id,
                    position=count,
                    question=f"Following your answer about {question.skill}: explain {concept} with a concrete example. How would you verify the result?",
                    concepts=[concept, "example", "test"],
                    skill="Follow-up",
                )
            )
    db.flush()
    return interview_data(db, user_id, session_id)


def complete_interview(db, user_id, session_id):
    session = owned(db, m.InterviewSession, session_id, user_id)
    data = interview_data(db, user_id, session_id)
    answered = [q for q in data["questions"] if q["feedback"]]
    if len(answered) != len(data["questions"]):
        from fastapi import HTTPException

        raise HTTPException(422, "Answer every question, including follow-ups, before finishing.")
    feedback = [q["feedback"]["rubric"] for q in answered]
    session.evaluation = {
        "score": round(sum(x["score"] for x in feedback) / len(feedback)),
        "dimensions": {
            key: round(sum(x["dimensions"][key] for x in feedback) / len(feedback))
            for key in feedback[0]["dimensions"]
        },
        "review_skills": list(
            dict.fromkeys(q["skill"] for q in answered if q["feedback"]["rubric"]["score"] < 70)
        ),
        "note": "Practice feedback only; local scoring measures response structure and concept mentions, not objective correctness.",
    }
    session.status = "completed"
    remember(
        db,
        user_id,
        "interview",
        f"{session.category} practice: {session.evaluation}",
        {"session_id": session_id},
    )
    db.flush()
    return session.evaluation
