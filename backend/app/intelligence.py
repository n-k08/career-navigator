import io
import re
import zipfile
from collections import Counter

from fastapi import HTTPException

from .llm import structured
from .schemas import ExtractedProfile

ONTOLOGY = {
    "Python": ["python", "python3"],
    "SQL": ["sql", "postgresql", "mysql", "sqlite"],
    "JavaScript": ["javascript", "js", "ecmascript"],
    "TypeScript": ["typescript"],
    "React": ["react", "react.js", "reactjs"],
    "Node.js": ["node.js", "nodejs"],
    "Docker": ["docker", "containerization", "containers"],
    "Kubernetes": ["kubernetes", "k8s"],
    "Git": ["git", "version control"],
    "Linux": ["linux", "unix"],
    "AWS": ["aws", "amazon web services"],
    "Azure": ["azure"],
    "GCP": ["gcp", "google cloud"],
    "Terraform": ["terraform", "infrastructure as code"],
    "CI/CD": ["ci/cd", "continuous integration", "github actions", "continuous delivery"],
    "FastAPI": ["fastapi"],
    "Django": ["django"],
    "REST APIs": ["rest api", "restful", "rest apis", "backend integration"],
    "Machine Learning": ["machine learning", "scikit-learn", "sklearn", "machine learning libraries"],
    "Pandas": ["pandas", "data manipulation"],
    "NumPy": ["numpy"],
    "PyTorch": ["pytorch", "torch"],
    "TensorFlow": ["tensorflow", "keras"],
    "NLP": ["nlp", "natural language processing"],
    "LLMs": ["llm", "llms", "large language models"],
    "LangGraph": ["langgraph"],
    "LangChain": ["langchain"],
    "RAG": ["rag", "retrieval augmented generation"],
    "Data Structures": ["data structures", "dsa"],
    "Algorithms": ["algorithms", "algorithm design"],
    "Java": ["java"],
    "C++": ["c++"],
    "C#": ["c#"],
    "Go": ["golang", "go language"],
    "HTML": ["html", "html5"],
    "CSS": ["css", "css3", "tailwind"],
    "Testing": ["pytest", "unit testing", "testing", "vitest", "playwright"],
    "Statistics": ["statistics", "statistical analysis"],
    "Data Visualization": ["visualization", "tableau", "power bi", "recharts"],
    "Communication": ["communication", "presentations", "stakeholder"],
    "Leadership": ["leadership", "mentored", "mentoring"],
    "Collaboration": ["collaboration", "teamwork", "cross-functional"],
    "Problem Solving": ["problem solving", "problem-solving"],
}


def contains(text, phrase):
    return bool(re.search(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", text, re.I))


def canonical(name):
    clean = name.strip()[:100]
    for key, aliases in ONTOLOGY.items():
        if clean.lower() == key.lower() or clean.lower() in aliases:
            return key
    return clean


def extract_skills(text):
    return [name for name, aliases in ONTOLOGY.items() if any(contains(text, a) for a in [name] + aliases)]


def infer_job_requirements(text):
    """Conservative section/phrase classification; explicit user lists override this fallback."""
    required, preferred = set(), set()
    preferred_section = False
    for line in text.splitlines():
        if re.match(r"^\s*(preferred|nice.to.have|bonus|desirable)", line, re.I):
            preferred_section = True
        elif re.match(r"^\s*(required|requirements|must.have|essential|responsibilities)", line, re.I):
            preferred_section = False
        for clause in re.split(r"(?<=[.!?;])\s+", line):
            is_preferred = preferred_section or bool(
                re.search(r"preferred|nice.to.have|bonus|desirable|a plus", clause, re.I)
            )
            (preferred if is_preferred else required).update(extract_skills(clause))
    return sorted(required), sorted(preferred - required)


def skill_evidence(text, name):
    aliases = [name] + ONTOLOGY.get(name, [])
    lines = [
        line.strip()
        for line in text.splitlines()
        if len(line.strip()) > 12 and any(contains(line, a) for a in aliases)
    ]
    contextual = [
        line
        for line in lines
        if re.search(
            r"\b(built|developed|implemented|deployed|designed|created|tested|automated|analyzed|led)\b",
            line,
            re.I,
        )
    ]
    return {
        "status": "partial" if contextual else "claimed",
        "evidence": [
            {
                "text": x[:1500],
                "source": "resume",
                "verification": "self-reported",
                "contextual": x in contextual,
            }
            for x in (contextual or lines)[:4]
        ],
    }


def parse_document(content: bytes, filename: str):
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(413, "Resume must be smaller than 10 MB")
    suffix = filename.lower().rsplit(".", 1)[-1]
    try:
        if suffix == "pdf" and content.startswith(b"%PDF-"):
            import pymupdf

            with pymupdf.open(stream=content, filetype="pdf") as doc:
                if doc.is_encrypted or len(doc) > 100:
                    raise ValueError("Encrypted PDF or more than 100 pages")
                text = "\n".join(page.get_text() for page in doc)
        elif suffix == "docx" and content.startswith(b"PK"):
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                if (
                    sum(x.file_size for x in z.infolist()) > 30 * 1024 * 1024
                    or len(z.infolist()) > 1000
                    or "word/document.xml" not in z.namelist()
                ):
                    raise ValueError("Invalid or oversized Word document")
            from docx import Document

            doc = Document(io.BytesIO(content))
            text = "\n".join(
                [p.text for p in doc.paragraphs]
                + [cell.text for table in doc.tables for row in table.rows for cell in row.cells]
            )
        else:
            raise ValueError("File signature does not match PDF or DOCX")
    except Exception as exc:
        raise HTTPException(
            422, "Could not read this document. Upload an unencrypted PDF or DOCX under 100 pages."
        ) from exc
    text = text.replace("\x00", "").strip()[:150000]
    if len(text) < 30:
        raise HTTPException(422, "No readable text found. Scanned PDFs need OCR before upload.")
    return text


def analyze_resume(text):
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    sections = {"education": [], "experience": [], "projects": [], "certifications": []}
    current = None
    for line in lines:
        header = re.sub(r"[^a-z ]", "", line.lower()).strip()
        found = next(
            (
                k
                for k in sections
                if header in [k, "work " + k, "professional " + k, "academic " + k, "personal " + k]
            ),
            None,
        )
        if found:
            current = found
        elif header in ["skills", "technical skills", "summary", "achievements", "contact", "interests"]:
            current = None
        elif current:
            sections[current].append(line[:1500])
    first = lines[0]
    name = (
        first
        if 1 < len(first.split()) <= 5 and not re.search(r"[@\d:/]|resume|curriculum", first, re.I)
        else ""
    )
    extracted = ExtractedProfile(name=name, **sections)
    model, inference = structured(
        "Extract only fields directly evidenced by exact excerpts in the resume. Preserve original wording for all list entries.",
        {"resume": text[:40000]},
        ExtractedProfile,
    )
    if model:
        for key in sections:
            verified = [
                entry for entry in getattr(model, key) if entry and entry.casefold() in text.casefold()
            ]
            if verified:
                setattr(extracted, key, verified)
        if model.name and model.name.casefold() in text.casefold():
            extracted.name = model.name[:120]
    duplicates = [line for line, count in Counter(lines).items() if count > 1 and len(line) > 40]
    checks = {
        "contact": bool(re.search(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}", text)),
        "education": bool(extracted.education),
        "experience_or_projects": bool(extracted.experience or extracted.projects),
        "skills": bool(extract_skills(text)),
        "measurable_achievements": bool(
            re.search(
                r"\b\d+(?:\.\d+)?\s*(?:%|users|customers|hours|requests|seconds|projects)\b", text, re.I
            )
        ),
        "readability": 100 <= len(text.split()) <= 1500,
        "originality": not duplicates,
    }
    hints = {
        "contact": "Add a contact email.",
        "education": "Add an Education section.",
        "experience_or_projects": "Describe your work or projects in a named section.",
        "skills": "List relevant skills using recognizable terminology.",
        "measurable_achievements": "Add measured outcomes where you can support the numbers.",
        "readability": "Aim for concise, readable text (roughly 100–1,500 words).",
        "originality": "Remove repetitive statements.",
    }
    return {
        "profile": extracted.model_dump(),
        "skills": [{"name": name, **skill_evidence(text, name)} for name in extract_skills(text)],
        "quality": round(100 * sum(checks.values()) / len(checks)),
        "checks": checks,
        "suggestions": [hints[k] for k, v in checks.items() if not v],
        "duplicates": duplicates[:10],
        "inference": inference,
        "note": "Heuristic document review. Resume evidence is self-reported and does not establish mastery.",
    }
