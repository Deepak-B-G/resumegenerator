"""Unit tests for the ATS scoring engine."""

from __future__ import annotations

import pytest

from resumeforge.ats_scorer import (
    _score_hard_skills,
    _score_keyword_frequency,
    _score_soft_skills,
    _score_title,
    score,
)
from resumeforge.models import (
    ATSResult,
    ContactInfo,
    EducationEntry,
    GapItem,
    JDData,
    JobEntry,
    ProjectEntry,
    ResumeData,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

def make_jd(**kwargs) -> JDData:
    defaults = dict(
        title="Data Analyst",
        company="Acme Corp",
        location="Austin, TX",
        required_hard_skills=["SQL", "Python", "Tableau", "dbt"],
        preferred_hard_skills=["Snowflake", "Airflow"],
        soft_skills=["cross-functional", "stakeholder management"],
        responsibilities=["Build dashboards", "Write SQL queries"],
        high_freq_keywords={"sql": 4, "python": 3, "tableau": 2, "dbt": 2},
    )
    defaults.update(kwargs)
    return JDData(**defaults)


def make_resume(**kwargs) -> ResumeData:
    defaults = dict(
        contact=ContactInfo(name="Test User", email="test@example.com"),
        summary="Data Analyst with 3 years experience in SQL and Python.",
        skills={"Programming": ["Python", "SQL"], "BI": ["Tableau", "dbt"]},
        experience=[
            JobEntry(
                title="Data Analyst",
                company="Corp A",
                start_date="Jan 2022",
                end_date="Present",
                bullets=[
                    "Built SQL dashboards using Tableau for executive team.",
                    "Automated dbt models reducing pipeline time by 30%.",
                ],
            )
        ],
        projects=[
            ProjectEntry(
                title="Analytics Platform",
                tech_stack="Python, SQL",
                bullets=["Built self-serve analytics using Python and SQL."],
            )
        ],
        education=[
            EducationEntry(degree="BS Computer Science", institution="State University", graduation_year="2021")
        ],
    )
    defaults.update(kwargs)
    return ResumeData(**defaults)


# ── Hard Skills Scoring ───────────────────────────────────────────────────────

class TestHardSkillsScoring:
    def test_all_required_skills_present(self):
        jd = make_jd()
        resume = make_resume()
        full_text = "SQL Python Tableau dbt Snowflake Airflow"
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        s, matched, missing, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert s == 40.0
        assert len(missing) == 0
        assert len(gap) == 0

    def test_no_skills_match(self):
        jd = make_jd()
        full_text = "spreadsheets word processing"
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        s, matched, missing, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert s == 0.0
        assert len(missing) == len(jd.required_hard_skills) + len(jd.preferred_hard_skills)

    def test_partial_skills_score(self):
        jd = make_jd()
        # Only SQL and Python present out of 4 required
        full_text = "SQL Python"
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        s, matched, missing, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert s > 0
        assert s < 40.0
        assert "SQL" in matched
        assert "Python" in matched
        assert "Tableau" in missing
        assert "dbt" in missing

    def test_gap_sorted_by_frequency(self):
        jd = make_jd(
            required_hard_skills=["SQL", "Tableau"],
            high_freq_keywords={"sql": 5, "tableau": 2},
        )
        full_text = "nothing relevant"
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        _, _, _, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert gap[0].skill == "SQL"  # higher frequency should be first
        assert gap[0].jd_frequency == 5

    def test_acronym_case_sensitive(self):
        """'AWS' must match 'AWS' but not 'aws'."""
        jd = make_jd(required_hard_skills=["AWS"], preferred_hard_skills=[])
        full_text = "uses aws services"  # lowercase
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        s, matched, missing, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert "AWS" not in matched  # case-sensitive for acronyms

    def test_empty_jd_skills(self):
        jd = make_jd(required_hard_skills=[], preferred_hard_skills=[])
        full_text = "Python SQL"
        full_lower = full_text.lower()
        full_norm = full_lower.replace(" ", "")

        s, matched, missing, gap = _score_hard_skills(jd, full_text, full_lower, full_norm)
        assert s == 40.0  # full score if no skills to check


# ── Title Scoring ─────────────────────────────────────────────────────────────

class TestTitleScoring:
    def test_exact_title_match(self):
        jd = make_jd(title="Data Analyst")
        full_text = "Experienced Data Analyst with 5 years"
        s = _score_title(jd, full_text, full_text.lower())
        assert s == 25.0

    def test_partial_title_match(self):
        jd = make_jd(title="Senior Data Analyst")
        full_text = "Data Analyst with experience"
        s = _score_title(jd, full_text, full_text.lower())
        assert s == 15.0  # partial match

    def test_missing_title(self):
        jd = make_jd(title="Machine Learning Engineer")
        full_text = "Software developer with coding skills"
        s = _score_title(jd, full_text, full_text.lower())
        assert s == 0.0


# ── Soft Skills Scoring ───────────────────────────────────────────────────────

class TestSoftSkillsScoring:
    def test_all_soft_skills_present(self):
        jd = make_jd(soft_skills=["cross-functional", "stakeholder management"])
        full_text_lower = "worked cross-functional with stakeholder management teams"
        s, matched, missing = _score_soft_skills(jd, full_text_lower)
        assert s == 15.0
        assert len(missing) == 0

    def test_no_soft_skills_in_jd(self):
        jd = make_jd(soft_skills=[])
        s, matched, missing = _score_soft_skills(jd, "any text")
        assert s == 15.0  # full score if JD has no soft skills

    def test_missing_soft_skills_penalized(self):
        jd = make_jd(soft_skills=["leadership", "communication", "teamwork"])
        s, matched, missing = _score_soft_skills(jd, "coding python sql")
        assert s < 15.0


# ── Keyword Frequency ─────────────────────────────────────────────────────────

class TestKeywordFrequency:
    def test_all_keywords_present(self):
        jd = make_jd(high_freq_keywords={"sql": 3, "python": 2})
        s = _score_keyword_frequency(jd, "uses sql and python for analytics")
        assert s == 10.0

    def test_low_freq_keywords_ignored(self):
        """Keywords appearing only once in JD should not count."""
        jd = make_jd(high_freq_keywords={"sql": 1, "python": 1, "tableau": 3})
        s = _score_keyword_frequency(jd, "tableau dashboards")
        assert s == 10.0  # only tableau counts (freq >= 2 after our filter)

    def test_missing_keywords_penalized(self):
        jd = make_jd(high_freq_keywords={"sql": 3, "python": 3, "tableau": 2})
        s = _score_keyword_frequency(jd, "excel word powerpoint")
        assert s == 0.0


# ── Full Score ────────────────────────────────────────────────────────────────

class TestFullScore:
    def test_perfect_score(self):
        jd = make_jd()
        resume = make_resume(
            summary="Data Analyst with SQL Python Tableau dbt Snowflake Airflow cross-functional stakeholder management.",
        )
        result = score(resume, jd)
        assert result.total_score > 85  # good match should score high

    def test_empty_resume_scores_low(self):
        jd = make_jd()
        resume = ResumeData(
            contact=ContactInfo(name="Empty"),
            summary="",
            skills={},
            experience=[],
            projects=[],
            education=[],
        )
        result = score(resume, jd)
        assert result.total_score < 20  # should be very low

    def test_result_structure(self):
        jd = make_jd()
        resume = make_resume()
        result = score(resume, jd)
        assert isinstance(result, ATSResult)
        assert 0 <= result.total_score <= 100
        assert result.hard_skills_score <= 40
        assert result.title_score <= 25
        assert result.soft_skills_score <= 15
        assert result.keyword_freq_score <= 10
        assert result.format_score <= 10

    def test_score_components_sum(self):
        jd = make_jd()
        resume = make_resume()
        result = score(resume, jd)
        component_sum = (
            result.hard_skills_score
            + result.title_score
            + result.soft_skills_score
            + result.keyword_freq_score
            + result.format_score
        )
        assert abs(result.total_score - component_sum) < 0.1
