"""
ATS Scoring Engine — pure Python, zero LLM calls.

Mimics Jobscan's scoring algorithm.

Weights (total = 100):
  Hard skills match    40
  Job title match      25
  Soft skills match    15
  Keyword frequency    10
  Format validation    10
"""

from __future__ import annotations

import re

from rapidfuzz import fuzz

from .models import ATSResult, GapItem, JDData, ResumeData, TailoredResume
from .skills_db import SOFT_SKILLS
from .utils import log, normalize_for_match

# ── Weights ────────────────────────────────────────────────────────────────────

HARD_SKILLS_WEIGHT = 40
TITLE_WEIGHT = 25
SOFT_SKILLS_WEIGHT = 15
KEYWORD_FREQ_WEIGHT = 10
FORMAT_WEIGHT = 10

# ── Matching Helpers ───────────────────────────────────────────────────────────

def _skill_in_text(skill: str, text: str, text_lower: str, text_norm: str) -> bool:
    """
    Check if a skill appears in text using the matching rules:
    - Acronym (all-caps ≤6 chars): case-sensitive word boundary
    - Multi-word / mixed: case-insensitive phrase match
    - Hyphenated variant: normalized comparison
    - rapidfuzz fallback ≥ 90 for multi-word synonyms
    """
    # Acronym
    if skill.isupper() and len(skill) <= 6:
        return bool(re.search(rf"\b{re.escape(skill)}\b", text))

    skill_lower = skill.lower()

    # Direct substring
    if skill_lower in text_lower:
        return True

    # Normalized (hyphens/underscores collapsed)
    if normalize_for_match(skill) in text_norm:
        return True

    # Fuzzy fallback for multi-word skills only
    if " " in skill and len(skill) > 5:
        score = fuzz.partial_ratio(skill_lower, text_lower)
        if score >= 90:
            return True

    return False


def _resume_full_text(resume) -> str:
    """Flatten all resume text fields into one searchable string."""
    parts: list[str] = []

    if isinstance(resume, ResumeData):
        parts.append(resume.summary)
        for category, skills in resume.skills.items():
            parts.append(category)
            parts.extend(skills)
        for job in resume.experience:
            parts.append(job.title)
            parts.append(job.company)
            parts.extend(job.bullets)
        for project in resume.projects:
            parts.append(project.title)
            parts.append(project.tech_stack)
            parts.extend(project.bullets)
        for edu in resume.education:
            parts.append(edu.degree)
            parts.append(edu.institution)
            parts.extend(edu.coursework)

    elif isinstance(resume, TailoredResume):
        parts.append(resume.summary)
        for category, skills in resume.skills.items():
            parts.append(category)
            parts.extend(skills)
        for job in resume.experience:
            parts.append(job.title)
            parts.append(job.company)
            parts.extend(job.bullets)
        for project in resume.projects:
            parts.append(project.title)
            parts.append(project.tech_stack)
            parts.extend(project.bullets)
        for edu in resume.education:
            parts.append(edu.degree)
            parts.append(edu.institution)
            parts.extend(edu.coursework)

    return " ".join(filter(None, parts))


# ── Scoring Components ─────────────────────────────────────────────────────────

def _score_hard_skills(
    jd: JDData, resume_text: str, resume_text_lower: str, resume_text_norm: str
) -> tuple[float, list[str], list[str], list[GapItem]]:
    """
    Score = (matched_required / total_required) * 30
           + (matched_preferred / total_preferred) * 10  [capped at 10]

    Required skills count 3x more than preferred toward the 40pt total.
    """
    all_jd_skills = jd.required_hard_skills + jd.preferred_hard_skills
    if not all_jd_skills:
        return HARD_SKILLS_WEIGHT, [], [], []

    matched: list[str] = []
    missing: list[str] = []
    gap_items: list[GapItem] = []

    # Required skills — worth 30 points combined
    req_matched = 0
    for skill in jd.required_hard_skills:
        if _skill_in_text(skill, resume_text, resume_text_lower, resume_text_norm):
            matched.append(skill)
            req_matched += 1
        else:
            missing.append(skill)
            freq = jd.high_freq_keywords.get(skill.lower(), 1)
            gap_items.append(GapItem(skill=skill, jd_frequency=freq, section="required"))

    req_score = (req_matched / len(jd.required_hard_skills) * 30) if jd.required_hard_skills else 30

    # Preferred skills — worth 10 points combined
    pref_matched = 0
    for skill in jd.preferred_hard_skills:
        if _skill_in_text(skill, resume_text, resume_text_lower, resume_text_norm):
            matched.append(skill)
            pref_matched += 1
        else:
            missing.append(skill)
            freq = jd.high_freq_keywords.get(skill.lower(), 1)
            gap_items.append(GapItem(skill=skill, jd_frequency=freq, section="preferred"))

    pref_score = (pref_matched / len(jd.preferred_hard_skills) * 10) if jd.preferred_hard_skills else 10

    total = min(req_score + pref_score, HARD_SKILLS_WEIGHT)

    # Sort gap by JD frequency descending (highest priority gaps first)
    gap_items.sort(key=lambda g: g.jd_frequency, reverse=True)

    return round(total, 2), matched, missing, gap_items


def _score_title(jd: JDData, resume_text: str, resume_text_lower: str) -> float:
    """
    Exact title match = 25pts
    Partial / synonym match = 15pts
    Missing = 0pts
    """
    title_lower = jd.title.lower()

    # Exact match
    if title_lower in resume_text_lower:
        return TITLE_WEIGHT

    # Partial match (any word in title found)
    title_words = [w for w in title_lower.split() if len(w) > 3]
    if title_words:
        matches = sum(1 for w in title_words if w in resume_text_lower)
        if matches / len(title_words) >= 0.6:
            return 15.0

    # rapidfuzz synonym check
    score = fuzz.partial_ratio(title_lower, resume_text_lower[:5000])
    if score >= 80:
        return 15.0

    return 0.0


def _score_soft_skills(
    jd: JDData, resume_text_lower: str
) -> tuple[float, list[str], list[str]]:
    """Score soft skill presence. Uses only skills that appear in the JD."""
    jd_soft = jd.soft_skills
    if not jd_soft:
        return SOFT_SKILLS_WEIGHT, [], []

    matched: list[str] = []
    missing: list[str] = []

    for skill in jd_soft:
        if skill.lower() in resume_text_lower:
            matched.append(skill)
        else:
            # rapidfuzz for soft skills (phrases vary a lot)
            score = fuzz.partial_ratio(skill.lower(), resume_text_lower)
            if score >= 85:
                matched.append(skill)
            else:
                missing.append(skill)

    ratio = len(matched) / len(jd_soft) if jd_soft else 1.0
    return round(ratio * SOFT_SKILLS_WEIGHT, 2), matched, missing


def _score_keyword_frequency(jd: JDData, resume_text_lower: str) -> float:
    """
    For each high-frequency JD keyword (≥2 occurrences in JD):
    check if it appears at least once in resume.
    Score = (present / total_high_freq) * 10
    """
    high_freq = {k: v for k, v in jd.high_freq_keywords.items() if v >= 2}
    if not high_freq:
        return KEYWORD_FREQ_WEIGHT

    present = sum(1 for kw in high_freq if kw in resume_text_lower)
    return round(present / len(high_freq) * KEYWORD_FREQ_WEIGHT, 2)


def _score_format(resume) -> float:
    """
    Format score — checks structural completeness.
    Each present section = 2pts (5 sections × 2 = 10pts max)
    """
    score = 0.0
    if isinstance(resume, (ResumeData, TailoredResume)):
        if resume.summary:
            score += 2
        if resume.skills:
            score += 2
        if resume.experience:
            score += 2
        if resume.projects:
            score += 2
        if resume.education:
            score += 2
    return score


# ── Main Entry Point ──────────────────────────────────────────────────────────

def score(resume: ResumeData | TailoredResume, jd: JDData) -> ATSResult:
    """Compute ATS score for a resume against a job description."""
    full_text = _resume_full_text(resume)
    full_text_lower = full_text.lower()
    full_text_norm = normalize_for_match(full_text)

    hard_score, matched_hard, missing_hard, gap = _score_hard_skills(
        jd, full_text, full_text_lower, full_text_norm
    )
    title_score = _score_title(jd, full_text, full_text_lower)
    soft_score, matched_soft, missing_soft = _score_soft_skills(jd, full_text_lower)
    kw_score = _score_keyword_frequency(jd, full_text_lower)
    fmt_score = _score_format(resume)

    total = round(hard_score + title_score + soft_score + kw_score + fmt_score, 1)

    result = ATSResult(
        total_score=total,
        hard_skills_score=hard_score,
        title_score=title_score,
        soft_skills_score=soft_score,
        keyword_freq_score=kw_score,
        format_score=fmt_score,
        matched_hard_skills=matched_hard,
        missing_hard_skills=missing_hard,
        matched_soft_skills=matched_soft,
        missing_soft_skills=missing_soft,
        gap_analysis=gap,
    )

    log.info(
        f"ATS score: {total:.1f}/100 "
        f"(hard={hard_score:.1f}, title={title_score:.1f}, "
        f"soft={soft_score:.1f}, kw={kw_score:.1f}, fmt={fmt_score:.1f})"
    )
    return result
