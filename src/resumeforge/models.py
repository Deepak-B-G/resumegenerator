"""Pydantic v2 data models shared across the entire pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────────────────────
# Job Description
# ─────────────────────────────────────────────────────────────────────────────

class JDData(BaseModel):
    title: str
    company: str
    location: str = ""
    required_hard_skills: list[str] = Field(default_factory=list)
    preferred_hard_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    high_freq_keywords: dict[str, int] = Field(default_factory=dict)  # word → JD frequency


# ─────────────────────────────────────────────────────────────────────────────
# Resume Sub-structures
# ─────────────────────────────────────────────────────────────────────────────

class ContactInfo(BaseModel):
    name: str
    phone: str = ""
    email: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    location: str = ""  # set to job city during tailoring


class JobEntry(BaseModel):
    title: str
    company: str
    location: str = ""
    start_date: str = ""
    end_date: str = ""          # "Present" for current role
    bullets: list[str] = Field(default_factory=list)


class ProjectEntry(BaseModel):
    title: str
    tech_stack: str = ""        # e.g., "Python, LangChain, FAISS"
    bullets: list[str] = Field(default_factory=list)


class EducationEntry(BaseModel):
    degree: str
    institution: str
    graduation_year: str = ""
    gpa: str = ""
    coursework: list[str] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Base & Tailored Resume
# ─────────────────────────────────────────────────────────────────────────────

class ResumeData(BaseModel):
    """Structured data extracted from the base PDF resume."""
    contact: ContactInfo
    summary: str = ""
    skills: dict[str, list[str]] = Field(default_factory=dict)  # category → [skill, ...]
    experience: list[JobEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)


class TailoredResume(BaseModel):
    """Claude's output — the tailored resume ready for PDF generation."""
    contact: ContactInfo
    summary: str
    skills: dict[str, list[str]] = Field(default_factory=dict)
    experience: list[JobEntry] = Field(default_factory=list)
    projects: list[ProjectEntry] = Field(default_factory=list)
    education: list[EducationEntry] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# ATS Scoring
# ─────────────────────────────────────────────────────────────────────────────

class GapItem(BaseModel):
    skill: str
    jd_frequency: int           # how many times it appears in the JD
    section: str = "unknown"    # "required" | "preferred"


class ATSResult(BaseModel):
    total_score: float          # 0-100
    hard_skills_score: float    # max 40
    title_score: float          # max 25
    soft_skills_score: float    # max 15
    keyword_freq_score: float   # max 10
    format_score: float         # max 10
    matched_hard_skills: list[str] = Field(default_factory=list)
    missing_hard_skills: list[str] = Field(default_factory=list)
    matched_soft_skills: list[str] = Field(default_factory=list)
    missing_soft_skills: list[str] = Field(default_factory=list)
    gap_analysis: list[GapItem] = Field(default_factory=list)


# ─────────────────────────────────────────────────────────────────────────────
# Quality Gates
# ─────────────────────────────────────────────────────────────────────────────

class GateResult(BaseModel):
    passed: bool
    hard_failures: list[str] = Field(default_factory=list)  # block output
    soft_warnings: list[str] = Field(default_factory=list)  # warn but allow


# ─────────────────────────────────────────────────────────────────────────────
# Pipeline Run Result
# ─────────────────────────────────────────────────────────────────────────────

class PipelineResult(BaseModel):
    jd: JDData
    base_resume: ResumeData
    pre_score: ATSResult
    tailored_resume: TailoredResume
    post_score: ATSResult
    gate_result: GateResult
    resume_pdf_path: str = ""
    cover_letter_pdf_path: str = ""
    retry_count: int = 0
