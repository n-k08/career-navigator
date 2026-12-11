import os
from functools import lru_cache

from .intelligence import canonical

EVIDENCE_CREDIT = {"demonstrated": 1, "partial": 0.7, "claimed": 0.4, "missing": 0}


@lru_cache(maxsize=1)
def embedding_model():
    name = os.getenv("EMBEDDING_MODEL", "")
    if not name:
        return None
    try:
        # Embeddings use PyTorch only. Avoid importing optional TensorFlow/Flax runtimes.
        os.environ.setdefault("USE_TF", "0")
        os.environ.setdefault("USE_FLAX", "0")
        if os.getenv("ALLOW_MODEL_DOWNLOAD", "false").lower() != "true":
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            name,
            device=os.getenv("EMBEDDING_DEVICE", "cpu"),
            local_files_only=os.getenv("ALLOW_MODEL_DOWNLOAD", "false").lower() != "true",
        )
    except Exception:
        return None


def embed(text):
    model = embedding_model()
    if model is None:
        return None
    return model.encode(text[:20000], normalize_embeddings=True).tolist()


def similarity(a, b):
    model = embedding_model()
    if model:
        vectors = model.encode([a[:10000], b[:10000]], normalize_embeddings=True)
        return max(0, min(1, float(vectors[0] @ vectors[1]))), "sentence embeddings"
    from sklearn.feature_extraction.text import TfidfVectorizer

    try:
        vectors = TfidfVectorizer(ngram_range=(1, 2)).fit_transform([a, b])
        return float((vectors[0] @ vectors[1].T).toarray()[0][0]), "TF-IDF fallback"
    except ValueError:
        return 0, "TF-IDF fallback"


def score_match(profile, pref, roles, candidate_skills, job, requirements):
    rows = []
    by_name = {canonical(s["name"]).lower(): s for s in candidate_skills}
    keyword_hits = 0
    for skill in requirements:
        record = by_name.get(canonical(skill["name"]).lower())
        if any(s["name"].casefold() == skill["name"].casefold() for s in candidate_skills):
            keyword_hits += 1
        status = record["status"] if record else "missing"
        rows.append(
            {
                **skill,
                "status": status,
                "credit": EVIDENCE_CREDIT.get(status, 0),
                "evidence": record["evidence"] if record else [],
            }
        )
    required = [r for r in rows if r["required"]]
    preferred = [r for r in rows if not r["required"]]
    scores = {
        "required": sum(r["credit"] for r in required) / len(required) if required else None,
        "preferred": sum(r["credit"] for r in preferred) / len(preferred) if preferred else None,
    }
    exp = profile.get("experience_years", 0)
    scores["experience"] = min(exp / job.min_experience, 1) if job.min_experience > 0 else None
    scores["education"] = (
        float(any(job.education.casefold() in e.casefold() for e in profile.get("education", [])))
        if job.education
        else None
    )
    locations = pref.get("locations", [])
    scores["location"] = (
        float(
            any(loc.lower() in job.location.lower() for loc in locations)
            or (pref.get("remote") and "remote" in job.location.lower())
        )
        if locations or pref.get("remote")
        else None
    )
    role_similarity, method = similarity(" ".join(roles), job.title) if roles else (0, "TF-IDF fallback")
    scores["role"] = (
        max(role_similarity, float(any(role.casefold() in job.title.casefold() for role in roles)))
        if roles
        else None
    )
    weights = pref["weights"]
    denominator = sum(weights[k] for k, v in scores.items() if v is not None)
    score = (
        round(100 * sum(weights[k] * v for k, v in scores.items() if v is not None) / denominator, 1)
        if denominator
        else 0
    )
    semantic, method = similarity(
        " ".join(s["name"] for s in candidate_skills), " ".join(s["name"] for s in requirements)
    )
    return {
        "score": score,
        "components": {
            k: {
                "score": round(v * 100, 1) if v is not None else None,
                "weight": weights[k],
                "explanation": {
                    "required": "Average evidence credit across required skills.",
                    "preferred": "Average evidence credit across preferred skills.",
                    "experience": f"{exp:g} candidate years / {job.min_experience:g} required years, capped at 100%.",
                    "education": "Explicit education requirement compared with profile text.",
                    "location": "Preferred location or remote preference compared with listing.",
                    "role": "Role title text similarity to saved target roles.",
                }[k],
            }
            for k, v in scores.items()
        },
        "skills": rows,
        "missing": [r["name"] for r in rows if r["status"] == "missing"],
        "matched": [r["name"] for r in rows if r["status"] != "missing"],
        "evidence_credit": EVIDENCE_CREDIT,
        "comparison": {
            "exact_keyword_coverage": round(keyword_hits / len(rows) * 100, 1) if rows else 0,
            "ontology_coverage": round(sum(r["status"] != "missing" for r in rows) / len(rows) * 100, 1)
            if rows
            else 0,
            "text_similarity": round(100 * semantic, 1),
            "method": method,
        },
        "note": "Compatibility is not a hiring probability. Unknown requirements are excluded and remaining weights renormalized. Semantic text similarity is shown separately; it never establishes skill mastery.",
        "next_steps": [f"Build evidence for {r['name']}." for r in rows if r["status"] != "demonstrated"][:5],
    }
