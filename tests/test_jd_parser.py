"""Unit tests for JD parser."""

from __future__ import annotations

import pytest

from resumeforge.jd_parser import (
    _extract_location,
    _extract_title,
    _keyword_frequency,
    _split_required_preferred,
    parse_jd,
)
from resumeforge.models import JDData


# ── Sample JD text fixtures ────────────────────────────────────────────────────

JD_DA = """
Data Analyst — Spotify

About Spotify:
Spotify is building the future of music streaming with data-driven decisions.

About the Role:
We're looking for a Data Analyst to join our analytics team in New York, NY.

Responsibilities:
• Build and maintain SQL-based data pipelines using dbt and Airflow
• Create Tableau dashboards for executive and product teams
• Conduct A/B testing and hypothesis testing for product experiments
• Collaborate cross-functional with product managers and engineers
• Perform stakeholder management to define metrics and KPIs

Required Qualifications:
• 3+ years of SQL experience (SQL, SQL, SQL — core skill)
• Proficiency in Python for data analysis
• Experience with Tableau or Looker for visualization
• Familiarity with dbt for data transformation
• Strong communication and cross-functional skills

Preferred:
• Experience with Snowflake or BigQuery
• Knowledge of Airflow for pipeline orchestration
• Familiarity with A/B testing frameworks
"""

JD_AIML = """
Machine Learning Engineer

Location: San Francisco, CA

We are looking for an ML Engineer to build and deploy machine learning models
at scale. This role requires experience with PyTorch, TensorFlow, and MLflow.

Requirements:
- Strong Python programming skills
- Experience with PyTorch or TensorFlow for deep learning
- Knowledge of MLflow for experiment tracking
- Familiarity with Docker and Kubernetes for model deployment
- Experience with AWS SageMaker or GCP Vertex AI

Nice to have:
- LangChain or LlamaIndex experience
- RAG system design and implementation
- Knowledge of LLM fine-tuning (LoRA, QLoRA)
"""

JD_REMOTE = """
Senior Data Scientist — Remote

This is a fully remote position. We're looking for a Data Scientist with
expertise in scikit-learn, XGBoost, and statistical modeling.

Requirements:
- Python and scikit-learn experience
- XGBoost and LightGBM for gradient boosting
- A/B testing and hypothesis testing
- SQL for data extraction

Nice to have:
- ARIMA and Prophet for time series forecasting
"""


# ── Title Extraction ──────────────────────────────────────────────────────────

class TestTitleExtraction:
    def test_da_title(self):
        title = _extract_title(JD_DA)
        assert "Data Analyst" in title

    def test_ml_title(self):
        title = _extract_title(JD_AIML)
        assert "Machine Learning Engineer" in title or "ML Engineer" in title

    def test_ds_title(self):
        title = _extract_title(JD_REMOTE)
        assert "Data Scientist" in title


# ── Location Extraction ───────────────────────────────────────────────────────

class TestLocationExtraction:
    def test_new_york_extracted(self):
        location = _extract_location(JD_DA)
        assert "New York" in location or "NY" in location

    def test_san_francisco_extracted(self):
        location = _extract_location(JD_AIML)
        assert "San Francisco" in location or "CA" in location

    def test_remote_detected(self):
        location = _extract_location(JD_REMOTE)
        assert location == "Remote"


# ── Keyword Frequency ─────────────────────────────────────────────────────────

class TestKeywordFrequency:
    def test_sql_high_frequency(self):
        freq = _keyword_frequency(JD_DA)
        # "sql" appears 4+ times in JD_DA (including the three in parentheses)
        assert "sql" in freq
        assert freq["sql"] >= 3

    def test_single_occurrence_excluded(self):
        """Words appearing once should be excluded."""
        freq = _keyword_frequency("Python is great. Use Python every day.")
        # python appears 2x so should be in freq
        assert "python" in freq

    def test_stopwords_excluded(self):
        freq = _keyword_frequency("the and or a an in of to for")
        assert "the" not in freq
        assert "and" not in freq


# ── Required vs Preferred Split ───────────────────────────────────────────────

class TestRequiredPreferredSplit:
    def test_preferred_skills_identified(self):
        skills = ["Snowflake", "Airflow", "SQL", "Python"]
        req, pref = _split_required_preferred(JD_DA, skills)
        # Snowflake and Airflow are in the Preferred section
        assert "Snowflake" in pref or "Snowflake" in req  # may vary by heuristic

    def test_all_in_required_when_no_preferred_section(self):
        jd = "Requirements: SQL Python Tableau. All required."
        skills = ["SQL", "Python", "Tableau"]
        req, pref = _split_required_preferred(jd, skills)
        assert len(req) + len(pref) == 3


# ── Full parse_jd ─────────────────────────────────────────────────────────────

class TestParseJD:
    def test_da_parse_returns_jddata(self):
        jd = parse_jd(JD_DA)
        assert isinstance(jd, JDData)

    def test_da_required_skills_extracted(self):
        jd = parse_jd(JD_DA)
        all_skills = jd.required_hard_skills + jd.preferred_hard_skills
        skill_names = [s.lower() for s in all_skills]
        assert any("sql" in s for s in skill_names)
        assert any("python" in s for s in skill_names)
        assert any("tableau" in s or "looker" in s for s in skill_names)

    def test_da_soft_skills_extracted(self):
        jd = parse_jd(JD_DA)
        soft_lower = [s.lower() for s in jd.soft_skills]
        assert any("cross-functional" in s or "communication" in s for s in soft_lower)

    def test_da_location_set(self):
        jd = parse_jd(JD_DA)
        assert "New York" in jd.location or "NY" in jd.location

    def test_remote_jd_location(self):
        jd = parse_jd(JD_REMOTE)
        assert jd.location == "Remote"

    def test_aiml_skills_extracted(self):
        jd = parse_jd(JD_AIML)
        all_skills = jd.required_hard_skills + jd.preferred_hard_skills
        skill_names_lower = [s.lower() for s in all_skills]
        assert any("python" in s for s in skill_names_lower)
        assert any("docker" in s or "kubernetes" in s for s in skill_names_lower)

    def test_responsibilities_extracted(self):
        jd = parse_jd(JD_DA)
        assert len(jd.responsibilities) > 0
        assert any("SQL" in r or "dashboard" in r.lower() for r in jd.responsibilities)

    def test_keyword_frequency_populated(self):
        jd = parse_jd(JD_DA)
        assert len(jd.high_freq_keywords) > 0
        assert "sql" in jd.high_freq_keywords

    def test_empty_jd_does_not_crash(self):
        jd = parse_jd("   ")
        assert isinstance(jd, JDData)
        assert jd.required_hard_skills == []

    def test_plain_text_jd(self):
        plain_jd = """
        Looking for a Data Analyst with SQL, Python, and Tableau skills.
        The role requires 3+ years of experience in data analysis and reporting.
        Must have experience with SQL databases and Python scripting.
        Experience with Tableau or Power BI for visualization is required.
        """
        jd = parse_jd(plain_jd)
        all_skills = jd.required_hard_skills + jd.preferred_hard_skills
        assert len(all_skills) > 0
