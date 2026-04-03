"""
Job Description parser.

Extracts structured data from raw JD text using:
1. skills_db as primary skill matcher
2. spaCy NER as supplementary (catches novel terms)
3. Regex + keyword heuristics for title, company, location

No LLM calls — pure Python.
"""

from __future__ import annotations

import re
from collections import Counter

from rapidfuzz import fuzz

from .models import JDData
from .skills_db import ALL_HARD_SKILLS, SOFT_SKILLS
from .utils import log, normalize_for_match

# spaCy is optional at import time — loaded lazily so CLI starts fast
_nlp = None


def _get_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load("en_core_web_sm")
        except (ImportError, OSError):
            log.warning("spaCy en_core_web_sm not available — NER disabled. Run: python -m spacy download en_core_web_sm")
            _nlp = False
    return _nlp if _nlp is not False else None


# ── Skill Extraction ──────────────────────────────────────────────────────────

def _extract_skills_from_text(text: str, skill_pool: list[str]) -> list[str]:
    """
    Match skills from skill_pool against text.

    Rules:
    - Acronyms (all caps, ≤6 chars): exact case-sensitive match
    - Multi-word / mixed: case-insensitive phrase match
    - Hyphenated variants: normalize (e-commerce → ecommerce) before compare
    - rapidfuzz threshold ≥ 90 for synonym fallback (prevent false positives)
    """
    found: list[str] = []
    text_lower = text.lower()
    text_norm = normalize_for_match(text)

    for skill in skill_pool:
        # Acronym: exact case-sensitive word boundary match
        if skill.isupper() and len(skill) <= 6:
            pattern = rf"\b{re.escape(skill)}\b"
            if re.search(pattern, text):
                found.append(skill)
            continue

        # Multi-word / mixed case: case-insensitive
        skill_lower = skill.lower()
        if skill_lower in text_lower:
            found.append(skill)
            continue

        # Hyphenated variant normalization
        skill_norm = normalize_for_match(skill)
        if skill_norm in text_norm:
            found.append(skill)
            continue

        # rapidfuzz fuzzy fallback (only for multi-word skills, ≥ 90 threshold)
        if " " in skill and len(skill) > 5:
            score = fuzz.partial_ratio(skill_lower, text_lower)
            if score >= 90:
                found.append(skill)

    return list(dict.fromkeys(found))  # deduplicate, preserve order


def _extract_via_spacy(text: str, existing_skills: list[str]) -> list[str]:
    """Supplement with spaCy NER for ORG/PRODUCT entities not in skills_db."""
    nlp = _get_nlp()
    if nlp is None:
        return []

    doc = nlp(text[:50_000])  # cap for performance
    existing_lower = {s.lower() for s in existing_skills}
    extras: list[str] = []

    for ent in doc.ents:
        if ent.label_ in ("ORG", "PRODUCT", "WORK_OF_ART"):
            token = ent.text.strip()
            # Only add if looks like a tech term (no spaces or CamelCase/all-caps)
            if len(token) >= 2 and token.lower() not in existing_lower:
                if token[0].isupper() or token.isupper():
                    extras.append(token)

    return extras


# ── Title Extraction ──────────────────────────────────────────────────────────

_TITLE_PATTERNS = [
    r"(?:job title|position|role)[:\s]+([^\n]+)",
    r"^([A-Z][^\n]{5,60})$",   # standalone capitalized line near top
]

_COMMON_TITLES = [
    "Data Analyst", "Senior Data Analyst", "Staff Data Analyst",
    "Data Scientist", "Senior Data Scientist", "Staff Data Scientist",
    "Machine Learning Engineer", "ML Engineer", "Senior ML Engineer",
    "AI Engineer", "AI/ML Engineer", "Applied Scientist",
    "Data Engineer", "Senior Data Engineer",
    "Analytics Engineer", "Business Intelligence Engineer",
    "Business Intelligence Analyst", "BI Analyst",
    "Software Engineer", "Backend Engineer",
    "Research Scientist", "Applied ML Researcher",
]


def _extract_title(text: str) -> str:
    """Best-effort job title extraction."""
    text_lower = text.lower()

    # Try exact known titles first
    for title in _COMMON_TITLES:
        if title.lower() in text_lower:
            return title

    # Regex patterns
    for pattern in _TITLE_PATTERNS:
        match = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            if 3 <= len(candidate) <= 80:
                return candidate

    return "Unknown Role"


# ── Company / Location Extraction ─────────────────────────────────────────────

def _extract_company(text: str) -> str:
    patterns = [
        r"(?:company|employer|organization|about us)[:\s]+([A-Z][^\n]{2,60})",
        r"^([A-Z][a-zA-Z\s&,\.]{2,40})\s+is\s+(?:a|an|the)\s+",
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def _extract_location(text: str) -> str:
    """Extract city/state from JD. Returns '' if remote."""
    remote_pattern = r"\b(?:remote|fully remote|work from home|WFH)\b"
    if re.search(remote_pattern, text, re.IGNORECASE):
        return "Remote"

    # Common city/state patterns
    location_pattern = r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)*,\s*[A-Z]{2})\b"
    matches = re.findall(location_pattern, text)
    if matches:
        return matches[0]

    return ""


# ── Keyword Frequency ─────────────────────────────────────────────────────────

_STOP_WORDS = {
    "the", "and", "or", "a", "an", "in", "of", "to", "for", "with",
    "is", "are", "be", "will", "you", "we", "our", "your", "this",
    "that", "have", "has", "it", "on", "at", "by", "from", "as",
    "their", "they", "but", "not", "all", "can", "do", "if", "up",
    "about", "into", "through", "during", "also", "more", "other",
    "than", "then", "when", "who", "which", "what", "how",
}


def _keyword_frequency(text: str) -> dict[str, int]:
    """Count non-trivial word frequency — used for keyword_freq scoring."""
    words = re.findall(r"\b[a-zA-Z][a-zA-Z0-9+#\-\.]{2,}\b", text.lower())
    counts = Counter(w for w in words if w not in _STOP_WORDS)
    # Only keep words appearing 2+ times
    return {w: c for w, c in counts.items() if c >= 2}


# ── Required vs Preferred Split ───────────────────────────────────────────────

def _split_required_preferred(text: str, skills: list[str]) -> tuple[list[str], list[str]]:
    """
    Heuristically split skills into required vs preferred based on JD context.
    Look for "required", "must have" vs "preferred", "nice to have", "plus".
    """
    # Find sections
    preferred_section_pattern = r"(?:preferred|nice.to.have|bonus|plus|desired)[^\n]*\n(.*?)(?=\n[A-Z]|\Z)"
    preferred_text = ""
    for m in re.finditer(preferred_section_pattern, text, re.IGNORECASE | re.DOTALL):
        preferred_text += m.group(1) + " "

    preferred: list[str] = []
    required: list[str] = []

    for skill in skills:
        if skill.lower() in preferred_text.lower():
            preferred.append(skill)
        else:
            required.append(skill)

    return required, preferred


# ── Main Entry Point ──────────────────────────────────────────────────────────

def parse_jd(jd_text: str) -> JDData:
    """Parse a raw job description string into structured JDData."""
    log.info("Parsing job description...")

    title = _extract_title(jd_text)
    company = _extract_company(jd_text)
    location = _extract_location(jd_text)

    # Extract all hard skills mentioned in JD
    all_skills = _extract_skills_from_text(jd_text, ALL_HARD_SKILLS)

    # Supplement with spaCy
    spacy_extras = _extract_via_spacy(jd_text, all_skills)
    all_skills = list(dict.fromkeys(all_skills + spacy_extras))

    required_skills, preferred_skills = _split_required_preferred(jd_text, all_skills)

    # Soft skills
    soft_skills = _extract_skills_from_text(jd_text, SOFT_SKILLS)

    # Responsibilities (bullet lines in the JD)
    resp_pattern = r"(?:^|\n)\s*[•\-\*]\s*(.+)"
    responsibilities = [
        m.group(1).strip()
        for m in re.finditer(resp_pattern, jd_text)
        if len(m.group(1).strip()) > 20
    ][:20]  # cap at 20

    kw_freq = _keyword_frequency(jd_text)

    jd = JDData(
        title=title,
        company=company,
        location=location,
        required_hard_skills=required_skills,
        preferred_hard_skills=preferred_skills,
        soft_skills=soft_skills,
        responsibilities=responsibilities,
        high_freq_keywords=kw_freq,
    )

    log.info(
        f"JD parsed: title='{title}', company='{company}', "
        f"{len(required_skills)} required + {len(preferred_skills)} preferred skills, "
        f"{len(soft_skills)} soft skills"
    )
    return jd
