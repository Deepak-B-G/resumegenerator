"""
Quality Gates — run after tailoring, before PDF generation.

8 hard gates (block output if any fail)
4 soft gates (warn but allow output)
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pdfplumber

from .models import ATSResult, GateResult, TailoredResume
from .utils import log, strip_bullets

# ── Hard Gates ────────────────────────────────────────────────────────────────

def _gate_no_emdash(tailored: TailoredResume) -> str | None:
    """No em-dashes (—) anywhere in the resume."""
    all_text = _flatten_text(tailored)
    if "—" in all_text:
        count = all_text.count("—")
        return f"Em-dash (—) found {count} time(s). Replace with comma or rewrite."
    return None


def _gate_no_hyphen_bullets(tailored: TailoredResume) -> str | None:
    """No lines using ' - ' as a bullet marker."""
    for job in tailored.experience:
        for bullet in job.bullets:
            if re.match(r"^\s*-\s", bullet):
                return f"Hyphen used as bullet marker in experience: '{bullet[:60]}...'"
    for proj in tailored.projects:
        for bullet in proj.bullets:
            if re.match(r"^\s*-\s", bullet):
                return f"Hyphen used as bullet marker in project: '{bullet[:60]}...'"
    return None


def _gate_bullet_length(tailored: TailoredResume) -> str | None:
    """Every bullet must be ≤ 220 plain-text characters."""
    violations: list[str] = []
    for job in tailored.experience:
        for bullet in job.bullets:
            clean = strip_bullets(bullet)
            if len(clean) > 220:
                violations.append(f"'{clean[:60]}...' ({len(clean)} chars, max 220)")
    for proj in tailored.projects:
        for bullet in proj.bullets:
            clean = strip_bullets(bullet)
            if len(clean) > 220:
                violations.append(f"'{clean[:60]}...' ({len(clean)} chars, max 220)")
    if violations:
        return "Bullets exceed 220-char limit:\n  " + "\n  ".join(violations[:5])
    return None


def _gate_ats_score(post_score: ATSResult, threshold: float = 90.0) -> str | None:
    """ATS score must be ≥ threshold (default 90)."""
    if post_score.total_score < threshold:
        return (
            f"ATS score {post_score.total_score:.1f} is below {threshold}. "
            f"Missing skills: {', '.join(post_score.missing_hard_skills[:5])}"
        )
    return None


def _gate_no_missing_required_skills(post_score: ATSResult) -> str | None:
    """No required hard skills from JD should be absent."""
    # Only check required (section="required") skills
    missing_required = [
        g.skill for g in post_score.gap_analysis
        if g.section == "required"
    ]
    if missing_required:
        return f"Required JD skills still missing: {', '.join(missing_required[:5])}"
    return None


def _gate_no_invented_content(tailored: TailoredResume, base_contact_name: str) -> str | None:
    """Name must match the base resume (sanity check against hallucination)."""
    if tailored.contact.name and base_contact_name:
        if tailored.contact.name.lower() != base_contact_name.lower():
            return (
                f"Candidate name changed: '{base_contact_name}' → '{tailored.contact.name}'. "
                "Claude may have hallucinated."
            )
    return None


def _gate_summary_no_company_name(tailored: TailoredResume, jd_company: str) -> str | None:
    """Summary must not mention the company the candidate is applying to."""
    if not jd_company:
        return None
    summary_lower = tailored.summary.lower()
    company_lower = jd_company.lower()
    # Check for key words from company name (skip common words)
    company_words = [w for w in company_lower.split() if len(w) > 3]
    for word in company_words:
        if word in summary_lower:
            return (
                f"Summary mentions '{word}' from target company '{jd_company}'. "
                "Candidate has not worked there — remove company name from summary."
            )
    return None


def _gate_section_order(tailored: TailoredResume) -> str | None:
    """Verify all required sections are present."""
    missing: list[str] = []
    if not tailored.summary:
        missing.append("Summary")
    if not tailored.skills:
        missing.append("Technical Skills")
    if not tailored.experience:
        missing.append("Professional Experience")
    if not tailored.education:
        missing.append("Education")
    if missing:
        return f"Missing required sections: {', '.join(missing)}"
    return None


def _gate_experience_count(tailored: TailoredResume, expected_count: int) -> str | None:
    """Tailored resume must have at least as many experience entries as the base resume."""
    if expected_count <= 0:
        return None
    actual = len(tailored.experience)
    if actual < expected_count:
        return (
            f"Experience entries dropped: base resume had {expected_count} job(s), "
            f"tailored resume has only {actual}. Include ALL {expected_count} entries."
        )
    return None


def _gate_no_markdown_artifacts(tailored: TailoredResume) -> str | None:
    """No ** markdown artifacts allowed in skills category keys."""
    for key in tailored.skills.keys():
        if "**" in key:
            return (
                f"Markdown ** artifact in skills key: '{key}'. "
                "Output plain-text keys — the DOCX builder applies bold automatically."
            )
    return None


# ── Soft Gates ────────────────────────────────────────────────────────────────

def _soft_gate_margin_symmetry(pdf_path: str | Path | None) -> str | None:
    """Top margin ≈ bottom margin (diff < 3pt)."""
    if not pdf_path:
        return None
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            page = pdf.pages[0]
            chars = page.chars
            if not chars:
                return "No characters found in PDF — cannot verify margins."
            min_y = min(c["top"] for c in chars)
            max_y = max(c["bottom"] for c in chars)
            top_margin = min_y
            bottom_margin = page.height - max_y
            diff = abs(top_margin - bottom_margin)
            if diff >= 3:
                return (
                    f"Margin asymmetry: top={top_margin:.1f}pt, bottom={bottom_margin:.1f}pt, "
                    f"diff={diff:.1f}pt (target < 3pt)"
                )
    except Exception as exc:
        return f"Margin check failed: {exc}"
    return None


def _soft_gate_bottom_gap(pdf_path: str | Path | None) -> str | None:
    """Bottom margin should be < 36pt (0.5in) — avoid large blank space."""
    if not pdf_path:
        return None
    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            page = pdf.pages[0]
            chars = page.chars
            if not chars:
                return None
            max_y = max(c["bottom"] for c in chars)
            bottom_margin = page.height - max_y
            if bottom_margin > 36:
                return (
                    f"Large blank gap at bottom: {bottom_margin:.1f}pt "
                    f"(threshold 36pt). Spacing fill loop should fix this."
                )
    except Exception:
        pass
    return None


def _soft_gate_word_repetition(tailored: TailoredResume) -> str | None:
    """No single word (≥5 chars) should appear 5+ times across bullets."""
    all_bullets: list[str] = []
    for job in tailored.experience:
        all_bullets.extend(job.bullets)
    for proj in tailored.projects:
        all_bullets.extend(proj.bullets)

    words = re.findall(r"\b[a-zA-Z]{5,}\b", " ".join(all_bullets).lower())
    # Exclude common allowed words
    allow = {"built", "using", "across", "within", "through", "between", "platform",
              "system", "based", "driven", "powered", "service"}
    counts = Counter(w for w in words if w not in allow)
    repeated = [(w, c) for w, c in counts.items() if c >= 5]
    if repeated:
        top = sorted(repeated, key=lambda x: -x[1])[:3]
        return f"Word(s) repeated 5+ times in bullets: {top}"
    return None


def _soft_gate_verb_variety(tailored: TailoredResume) -> str | None:
    """First word (action verb) of each bullet within a job should be unique."""
    warnings: list[str] = []
    for job in tailored.experience:
        first_words = []
        for bullet in job.bullets:
            clean = strip_bullets(bullet)
            first_word = clean.split()[0].lower() if clean else ""
            first_words.append(first_word)

        dupes = [w for w, c in Counter(first_words).items() if c > 1 and w]
        if dupes:
            warnings.append(f"{job.company}: repeated verbs {dupes}")

    if warnings:
        return "Repeated action verbs in same job: " + "; ".join(warnings)
    return None


# ── Helpers ────────────────────────────────────────────────────────────────────

def _flatten_text(tailored: TailoredResume) -> str:
    parts = [tailored.summary]
    for job in tailored.experience:
        parts.extend(job.bullets)
    for proj in tailored.projects:
        parts.extend(proj.bullets)
    return " ".join(filter(None, parts))


# ── Main Entry Point ──────────────────────────────────────────────────────────

def run_gates(
    tailored: TailoredResume,
    post_score: ATSResult,
    base_contact_name: str = "",
    jd_company: str = "",
    pdf_path: str | Path | None = None,
    ats_threshold: float = 94.0,
    expected_experience_count: int = 0,
) -> GateResult:
    """Run all quality gates. Returns GateResult with failures and warnings."""

    hard_failures: list[str] = []
    soft_warnings: list[str] = []

    # ── Hard gates ──
    checks = [
        _gate_no_emdash(tailored),
        _gate_no_hyphen_bullets(tailored),
        _gate_bullet_length(tailored),
        _gate_no_markdown_artifacts(tailored),
        _gate_experience_count(tailored, expected_experience_count),
        _gate_ats_score(post_score, ats_threshold),
        _gate_no_missing_required_skills(post_score),
        _gate_no_invented_content(tailored, base_contact_name),
        _gate_summary_no_company_name(tailored, jd_company),
        _gate_section_order(tailored),
    ]
    hard_failures = [c for c in checks if c is not None]

    # ── Soft gates (only check PDF margins if PDF exists) ──
    soft_checks = [
        _soft_gate_margin_symmetry(pdf_path),
        _soft_gate_bottom_gap(pdf_path),
        _soft_gate_word_repetition(tailored),
        _soft_gate_verb_variety(tailored),
    ]
    soft_warnings = [c for c in soft_checks if c is not None]

    passed = len(hard_failures) == 0

    if hard_failures:
        log.warning(f"Quality gates FAILED ({len(hard_failures)} hard failures):")
        for f in hard_failures:
            log.warning(f"  ✗ {f}")
    else:
        log.info("All hard quality gates passed.")

    if soft_warnings:
        for w in soft_warnings:
            log.warning(f"  ⚠ {w}")

    return GateResult(passed=passed, hard_failures=hard_failures, soft_warnings=soft_warnings)
