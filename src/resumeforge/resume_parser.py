"""
Resume parser — extracts structured ResumeData from PDF files.

Uses pdfplumber for text extraction. Handles Calibri-formatted single-page
resumes with the section order: Summary → Technical Skills → Experience →
Projects → Education.
"""

from __future__ import annotations

import re
from pathlib import Path

import pdfplumber

from .models import (
    ContactInfo,
    EducationEntry,
    JobEntry,
    ProjectEntry,
    ResumeData,
)
from .utils import log

# ── Section Detection ──────────────────────────────────────────────────────────

_SECTION_HEADERS = {
    "summary": re.compile(r"^(SUMMARY|PROFESSIONAL SUMMARY|PROFILE)$", re.IGNORECASE),
    "skills": re.compile(r"^(TECHNICAL SKILLS?|SKILLS?|CORE COMPETENCIES)$", re.IGNORECASE),
    "experience": re.compile(r"^(EXPERIENCE|WORK EXPERIENCE|PROFESSIONAL EXPERIENCE)$", re.IGNORECASE),
    "projects": re.compile(r"^(PROJECTS?|PERSONAL PROJECTS?|KEY PROJECTS?)$", re.IGNORECASE),
    "education": re.compile(r"^(EDUCATION|ACADEMIC BACKGROUND)$", re.IGNORECASE),
}


def _detect_section(line: str) -> str | None:
    clean = line.strip()
    for name, pattern in _SECTION_HEADERS.items():
        if pattern.match(clean):
            return name
    return None


# ── Contact Extraction ─────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"[\+\(]?[\d\s\-\.\(\)]{10,15}")
_LINKEDIN_RE = re.compile(r"linkedin\.com/in/[\w\-]+", re.IGNORECASE)
_GITHUB_RE = re.compile(r"github\.com/[\w\-]+", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[\w\./\-]+")
_LOCATION_RE = re.compile(r"\b([A-Z][a-z]+(?:\s[A-Z][a-z]+)*,\s*[A-Z]{2})\b")


def _parse_contact(header_lines: list[str]) -> ContactInfo:
    """Extract contact info from the top few lines of the resume."""
    text = " ".join(header_lines)

    name = header_lines[0].strip() if header_lines else ""

    email = m.group(0) if (m := _EMAIL_RE.search(text)) else ""
    phone = m.group(0).strip() if (m := _PHONE_RE.search(text)) else ""

    linkedin = ""
    if m := _LINKEDIN_RE.search(text):
        linkedin = "https://" + m.group(0) if not m.group(0).startswith("http") else m.group(0)

    github = ""
    if m := _GITHUB_RE.search(text):
        github = "https://" + m.group(0) if not m.group(0).startswith("http") else m.group(0)

    # Portfolio: any URL that isn't linkedin/github
    portfolio = ""
    for m in _URL_RE.finditer(text):
        url = m.group(0)
        if "linkedin" not in url and "github" not in url:
            portfolio = url
            break

    location = m.group(1) if (m := _LOCATION_RE.search(text)) else ""

    return ContactInfo(
        name=name,
        phone=phone,
        email=email,
        linkedin=linkedin,
        github=github,
        portfolio=portfolio,
        location=location,
    )


# ── Skills Extraction ──────────────────────────────────────────────────────────

def _parse_skills(lines: list[str]) -> dict[str, list[str]]:
    """
    Parse technical skills section.
    Handles format: **Category:** Skill1, Skill2, ...
    Also handles plain comma-separated lines.
    """
    skills: dict[str, list[str]] = {}
    current_category = "General"

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # "Category: skill1, skill2"
        if ":" in line:
            parts = line.split(":", 1)
            category = re.sub(r"\*+", "", parts[0]).strip()
            skill_str = parts[1].strip() if len(parts) > 1 else ""
            if skill_str:
                skill_list = [s.strip() for s in skill_str.split(",") if s.strip()]
                if skill_list:
                    skills[category] = skill_list
                    current_category = category
        elif "," in line:
            # Continuation of previous category or ungrouped
            skill_list = [s.strip() for s in line.split(",") if s.strip()]
            if skill_list:
                skills.setdefault(current_category, []).extend(skill_list)

    return skills


# ── Experience Extraction ──────────────────────────────────────────────────────

_DATE_PATTERN = re.compile(
    r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s,]+\d{4}"
    r"|(\d{4})\s*[–\-]\s*(\d{4}|Present|Current|Now)",
    re.IGNORECASE,
)

_BULLET_RE = re.compile(r"^[•·\-–—\*]\s+")


def _is_bullet(line: str) -> bool:
    return bool(_BULLET_RE.match(line.strip()))


def _clean_bullet(line: str) -> str:
    return _BULLET_RE.sub("", line.strip()).strip()


def _parse_experience(lines: list[str]) -> list[JobEntry]:
    """
    Parse experience section into JobEntry objects.
    Heuristic: a line with a date range signals a new job block.
    """
    jobs: list[JobEntry] = []
    current: JobEntry | None = None
    title_buf: list[str] = []

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # Date line → new job block
        if _DATE_PATTERN.search(line_stripped):
            if current and title_buf:
                # Finalize previous job
                pass
            elif title_buf:
                # Build a new job from buffered title lines
                current = JobEntry(
                    title=title_buf[0] if title_buf else "",
                    company=title_buf[1] if len(title_buf) > 1 else "",
                )
                jobs.append(current)
                title_buf = []

            # Parse date range
            dates = _DATE_PATTERN.findall(line_stripped)
            start, end = "", "Present"
            raw_dates = _DATE_PATTERN.findall(line_stripped)
            if raw_dates:
                date_str = _DATE_PATTERN.search(line_stripped).group(0)
                parts = re.split(r"[–\-]", date_str)
                if len(parts) == 2:
                    start = parts[0].strip()
                    end = parts[1].strip()
                else:
                    start = date_str.strip()

            if current:
                current.start_date = start
                current.end_date = end
            continue

        if _is_bullet(line_stripped):
            if current:
                current.bullets.append(_clean_bullet(line_stripped))
            continue

        # Non-bullet, non-date: likely job title or company
        if current is None:
            title_buf.append(line_stripped)
        else:
            # Could be location or overflow title text
            if not current.location and _LOCATION_RE.search(line_stripped):
                current.location = line_stripped
            elif not current.company and len(line_stripped) < 60:
                current.company = line_stripped

    # Flush buffered title if no date encountered
    if title_buf and current is None:
        current = JobEntry(title=title_buf[0], company=title_buf[1] if len(title_buf) > 1 else "")
        jobs.append(current)

    return jobs


# ── Projects Extraction ────────────────────────────────────────────────────────

def _parse_projects(lines: list[str]) -> list[ProjectEntry]:
    """Parse projects section — each project starts with a non-bullet title line."""
    projects: list[ProjectEntry] = []
    current: ProjectEntry | None = None

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        if _is_bullet(line_stripped):
            if current:
                current.bullets.append(_clean_bullet(line_stripped))
        else:
            # New project title (or tech stack on same line)
            if "|" in line_stripped:
                parts = line_stripped.split("|", 1)
                title = parts[0].strip()
                tech = parts[1].strip()
            elif "–" in line_stripped or "—" in line_stripped:
                parts = re.split(r"[–—]", line_stripped, 1)
                title = parts[0].strip()
                tech = parts[1].strip() if len(parts) > 1 else ""
            else:
                title = line_stripped
                tech = ""

            current = ProjectEntry(title=title, tech_stack=tech)
            projects.append(current)

    return projects


# ── Education Extraction ───────────────────────────────────────────────────────

def _parse_education(lines: list[str]) -> list[EducationEntry]:
    """Parse education section."""
    entries: list[EducationEntry] = []
    current: EducationEntry | None = None

    for line in lines:
        line_stripped = line.strip()
        if not line_stripped:
            continue

        # GPA line
        gpa_match = re.search(r"GPA[:\s]+(\d\.\d+)", line_stripped, re.IGNORECASE)
        if gpa_match and current:
            current.gpa = gpa_match.group(1)
            continue

        # Coursework line
        if re.match(r"relevant coursework", line_stripped, re.IGNORECASE):
            if current:
                cw_part = re.sub(r"relevant coursework[:\s]*", "", line_stripped, flags=re.IGNORECASE)
                current.coursework = [c.strip() for c in cw_part.split(",") if c.strip()]
            continue

        # Graduation year
        year_match = re.search(r"\b(20\d{2}|19\d{2})\b", line_stripped)
        if year_match:
            if current:
                current.graduation_year = year_match.group(1)
            continue

        # Degree / institution line
        if current is None or len(line_stripped) > 10:
            degree = line_stripped
            institution = ""
            if "|" in degree:
                parts = degree.split("|", 1)
                degree = parts[0].strip()
                institution = parts[1].strip()
            elif "," in degree:
                parts = degree.split(",", 1)
                degree = parts[0].strip()
                institution = parts[1].strip()

            current = EducationEntry(degree=degree, institution=institution)
            entries.append(current)

    return entries


# ── PDF → Text ────────────────────────────────────────────────────────────────

def _extract_text_lines(pdf_path: Path) -> list[str]:
    """Extract text lines from PDF preserving reading order."""
    lines: list[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            text = page.extract_text(x_tolerance=3, y_tolerance=3)
            if text:
                lines.extend(text.split("\n"))
    return lines


# ── Main Entry Point ──────────────────────────────────────────────────────────

def parse_resume(pdf_path: str | Path) -> ResumeData:
    """Parse a resume PDF into structured ResumeData."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"Resume not found: {pdf_path}")

    log.info(f"Parsing resume: {pdf_path.name}")
    lines = _extract_text_lines(pdf_path)

    if not lines:
        raise ValueError(f"Could not extract text from {pdf_path.name}")

    # Split into sections
    sections: dict[str, list[str]] = {
        "header": [],
        "summary": [],
        "skills": [],
        "experience": [],
        "projects": [],
        "education": [],
    }
    current_section = "header"

    for line in lines:
        detected = _detect_section(line)
        if detected:
            current_section = detected
        else:
            sections[current_section].append(line)

    contact = _parse_contact(sections["header"])
    summary = " ".join(l.strip() for l in sections["summary"] if l.strip())
    skills = _parse_skills(sections["skills"])
    experience = _parse_experience(sections["experience"])
    projects = _parse_projects(sections["projects"])
    education = _parse_education(sections["education"])

    resume = ResumeData(
        contact=contact,
        summary=summary,
        skills=skills,
        experience=experience,
        projects=projects,
        education=education,
    )

    log.info(
        f"Resume parsed: {contact.name}, "
        f"{len(experience)} jobs, {len(projects)} projects, "
        f"{len(skills)} skill categories"
    )
    return resume
