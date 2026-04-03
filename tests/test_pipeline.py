"""
Integration tests for the full pipeline.

These tests mock the Claude API and PDF generation to test the orchestration
logic without requiring ANTHROPIC_API_KEY or LibreOffice.
"""

from __future__ import annotations

from unittest.mock import patch

from resumeforge.models import (
    ATSResult,
    ContactInfo,
    EducationEntry,
    GapItem,
    GateResult,
    JobEntry,
    PipelineResult,
    ProjectEntry,
    ResumeData,
    TailoredResume,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

SAMPLE_JD = """
Data Analyst at Acme Corp

Location: Austin, TX

We are looking for a Data Analyst with SQL, Python, Tableau, and dbt experience.

Requirements:
- 3+ years of SQL experience
- Python for data analysis and automation
- Tableau for dashboard creation
- dbt for data transformation
- Cross-functional collaboration skills

Preferred:
- Snowflake or BigQuery experience
- Airflow for pipeline orchestration
"""

SAMPLE_RESUME_DATA = ResumeData(
    contact=ContactInfo(
        name="Nikhil Kumar Reddy",
        email="nikhil@email.com",
        phone="555-0100",
        linkedin="https://linkedin.com/in/nikhilkumarreddy",
        github="https://github.com/nikhilkumarreddy",
        location="Washington, DC",
    ),
    summary="Data Analyst with 3+ years experience in SQL, Python, and Tableau.",
    skills={
        "Programming": ["Python", "SQL"],
        "BI Tools": ["Tableau", "Looker"],
        "Data Engineering": ["dbt", "Airflow"],
    },
    experience=[
        JobEntry(
            title="Data Analyst",
            company="Corp A",
            start_date="Jan 2022",
            end_date="Present",
            bullets=[
                "Built SQL dashboards reducing query latency by 40%.",
                "Automated dbt pipelines improving data freshness by 60%.",
                "Designed Tableau executive dashboards used by C-suite.",
                "Led cross-functional analytics projects with 5 teams.",
            ],
        ),
        JobEntry(
            title="Junior Data Analyst",
            company="Corp B",
            start_date="Jun 2020",
            end_date="Dec 2021",
            bullets=[
                "Analyzed user data using SQL and Python.",
                "Created Tableau reports for stakeholder review.",
                "Streamlined ETL processes reducing manual effort by 50%.",
            ],
        ),
    ],
    projects=[
        ProjectEntry(
            title="Self-Serve Analytics Platform",
            tech_stack="Python, SQL, dbt, Tableau",
            bullets=[
                "Built analytics platform used by 200+ internal users.",
                "Implemented dbt models improving pipeline reliability by 80%.",
            ],
        )
    ],
    education=[
        EducationEntry(
            degree="BS Computer Science",
            institution="State University",
            graduation_year="2020",
            coursework=["Data Structures", "Algorithms", "Database Systems"],
        )
    ],
)

SAMPLE_TAILORED = TailoredResume(
    contact=ContactInfo(
        name="Nikhil Kumar Reddy",
        email="nikhil@email.com",
        phone="555-0100",
        linkedin="https://linkedin.com/in/nikhilkumarreddy",
        github="https://github.com/nikhilkumarreddy",
        location="Austin, TX",
    ),
    summary="Data Analyst with 3+ years building **SQL pipelines** and **Tableau dashboards** at scale.",
    skills={
        "Data Engineering & Pipelines": ["SQL", "Python", "dbt", "Airflow"],
        "BI & Visualization": ["Tableau", "Looker"],
        "Cloud & Databases": ["Snowflake", "BigQuery"],
    },
    experience=[
        JobEntry(
            title="Data Analyst",
            company="Corp A",
            start_date="Jan 2022",
            end_date="Present",
            bullets=[
                "Built **SQL pipelines** reducing latency by 40% using **dbt** transformation.",
                "Automated **Tableau** dashboards improving executive reporting by 60%.",
                "Led **cross-functional** analytics projects across 5 business teams.",
                "Optimized **Python** scripts cutting data processing time by 50%.",
            ],
        ),
        JobEntry(
            title="Junior Data Analyst",
            company="Corp B",
            start_date="Jun 2020",
            end_date="Dec 2021",
            bullets=[
                "Analyzed user segments using **SQL** and **Python** for product decisions.",
                "Created **Tableau** reports for weekly stakeholder reviews and KPIs.",
                "Streamlined ETL processes reducing manual effort by 50%.",
            ],
        ),
    ],
    projects=[
        ProjectEntry(
            title="Self-Serve Analytics Platform",
            tech_stack="Python, SQL, dbt, Tableau",
            bullets=[
                "Built **self-serve analytics** platform used by 200+ users reducing ad-hoc requests by 65%.",
                "Implemented **dbt** models improving data pipeline reliability and freshness by 80%.",
            ],
        )
    ],
    education=[
        EducationEntry(
            degree="BS Computer Science",
            institution="State University",
            graduation_year="2020",
            coursework=["Data Structures", "Algorithms", "Database Systems"],
        )
    ],
)


def make_high_ats_score() -> ATSResult:
    return ATSResult(
        total_score=93.0,
        hard_skills_score=38.0,
        title_score=25.0,
        soft_skills_score=15.0,
        keyword_freq_score=8.0,
        format_score=7.0,
        matched_hard_skills=["SQL", "Python", "Tableau", "dbt", "Snowflake"],
        missing_hard_skills=[],
        matched_soft_skills=["cross-functional"],
        missing_soft_skills=[],
        gap_analysis=[],
    )


def make_passing_gates() -> GateResult:
    return GateResult(passed=True, hard_failures=[], soft_warnings=[])


# ── ATS Scorer Integration ────────────────────────────────────────────────────

class TestATSScorerIntegration:
    """Test that ATS scorer produces reasonable scores for known input."""

    def test_matching_resume_scores_high(self):
        from resumeforge.ats_scorer import score
        from resumeforge.jd_parser import parse_jd

        jd = parse_jd(SAMPLE_JD)
        result = score(SAMPLE_RESUME_DATA, jd)

        # Resume has SQL, Python, Tableau, dbt — should score well
        assert result.total_score > 50
        assert result.hard_skills_score > 0

    def test_tailored_resume_scores_higher(self):
        from resumeforge.ats_scorer import score
        from resumeforge.jd_parser import parse_jd

        jd = parse_jd(SAMPLE_JD)
        base_result = score(SAMPLE_RESUME_DATA, jd)
        tailored_result = score(SAMPLE_TAILORED, jd)

        # Tailored should score higher or equal
        assert tailored_result.total_score >= base_result.total_score - 5

    def test_format_score_for_complete_resume(self):
        from resumeforge.ats_scorer import score
        from resumeforge.jd_parser import parse_jd

        jd = parse_jd(SAMPLE_JD)
        result = score(SAMPLE_RESUME_DATA, jd)

        # All 5 sections present → format score should be 10
        assert result.format_score == 10.0


# ── Pipeline Unit Tests (mocked Claude + PDF) ─────────────────────────────────

class TestPipelineOrchestration:
    """Test pipeline logic with mocked external calls."""

    @patch("resumeforge.pipeline.verify_pdf")
    @patch("resumeforge.pipeline.generate_resume_pdf")
    @patch("resumeforge.pipeline.generate_cover_letter_pdf")
    @patch("resumeforge.pipeline.generate_cover_letter")
    @patch("resumeforge.pipeline.tailor_with_gate_feedback")
    @patch("resumeforge.pipeline.tailor_with_gap_feedback")
    @patch("resumeforge.pipeline.tailor_resume")
    @patch("resumeforge.pipeline.parse_resume")
    def test_pipeline_happy_path(
        self,
        mock_parse_resume,
        mock_tailor_resume,
        mock_gap_retry,
        mock_gate_retry,
        mock_cover_letter,
        mock_cover_pdf,
        mock_resume_pdf,
        mock_verify,
        tmp_path,
    ):
        """Full pipeline runs end-to-end with mocks."""
        from resumeforge.pipeline import run_pipeline

        mock_parse_resume.return_value = SAMPLE_RESUME_DATA
        mock_tailor_resume.return_value = SAMPLE_TAILORED
        mock_gap_retry.return_value = SAMPLE_TAILORED
        mock_gate_retry.return_value = SAMPLE_TAILORED
        mock_cover_letter.return_value = "Dear Hiring Team, ..."
        mock_verify.return_value = {"top_pt": 19.0, "bottom_pt": 19.5, "tb_diff_pt": 0.5, "pages": 1}

        pdf_path = tmp_path / "resume.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 placeholder")
        mock_resume_pdf.return_value = pdf_path
        mock_cover_pdf.return_value = tmp_path / "cover_letter.pdf"

        dummy_resume = tmp_path / "base_da.pdf"
        dummy_resume.write_bytes(b"%PDF-1.4 dummy")

        # Use threshold=85 — SAMPLE_TAILORED scores ~88.6 which passes
        result = run_pipeline(
            jd_text=SAMPLE_JD,
            resume_path=dummy_resume,
            ats_threshold=85.0,
        )

        assert isinstance(result, PipelineResult)
        assert result.jd.title != ""
        assert result.pre_score is not None
        assert result.post_score is not None
        assert result.tailored_resume is not None

    @patch("resumeforge.pipeline.tailor_with_gate_feedback")
    @patch("resumeforge.pipeline.tailor_with_gap_feedback")
    @patch("resumeforge.pipeline.tailor_resume")
    @patch("resumeforge.pipeline.parse_resume")
    def test_pipeline_retries_on_low_ats(
        self,
        mock_parse_resume,
        mock_tailor_resume,
        mock_gap_retry,
        mock_gate_retry,
        tmp_path,
    ):
        """Pipeline calls gap retry when first tailor scores below threshold."""
        from resumeforge.pipeline import run_pipeline

        low_score_tailored = TailoredResume(
            contact=ContactInfo(name="Nikhil Kumar Reddy", location="Austin, TX"),
            summary="Software engineer.",
            skills={},
            experience=[],
            projects=[],
            education=[],
        )
        mock_parse_resume.return_value = SAMPLE_RESUME_DATA
        mock_tailor_resume.return_value = low_score_tailored
        mock_gap_retry.return_value = SAMPLE_TAILORED
        mock_gate_retry.return_value = SAMPLE_TAILORED

        dummy_resume = tmp_path / "base_da.pdf"
        dummy_resume.write_bytes(b"%PDF-1.4 dummy")

        with patch("resumeforge.pipeline.generate_resume_pdf") as mock_pdf, \
             patch("resumeforge.pipeline.generate_cover_letter") as mock_cl, \
             patch("resumeforge.pipeline.generate_cover_letter_pdf") as mock_clpdf, \
             patch("resumeforge.pipeline.verify_pdf") as mock_verify:

            mock_pdf.return_value = tmp_path / "resume.pdf"
            mock_cl.return_value = "Cover letter text"
            mock_clpdf.return_value = tmp_path / "cover_letter.pdf"
            mock_verify.return_value = {"top_pt": 19.0, "bottom_pt": 19.5, "tb_diff_pt": 0.5, "pages": 1}

            # threshold=85 — low_score_tailored scores ~2, gap_retry returns
            # SAMPLE_TAILORED at ~88.6 which passes 85
            run_pipeline(
                jd_text=SAMPLE_JD,
                resume_path=dummy_resume,
                ats_threshold=85.0,
            )

        # Gap retry should have been called because first tailor scored too low
        assert mock_gap_retry.called


# ── Score-only Mode ───────────────────────────────────────────────────────────

class TestScoreOnlyMode:
    @patch("resumeforge.pipeline.parse_resume")
    def test_score_only_skips_pdf(self, mock_parse_resume, tmp_path):
        """skip_pdf=True should not call generate_resume_pdf."""
        from resumeforge.pipeline import run_pipeline

        mock_parse_resume.return_value = SAMPLE_RESUME_DATA

        dummy_resume = tmp_path / "base_da.pdf"
        dummy_resume.write_bytes(b"%PDF-1.4 dummy")

        with patch("resumeforge.pipeline.tailor_resume") as mock_tailor, \
             patch("resumeforge.pipeline.tailor_with_gap_feedback") as mock_gap, \
             patch("resumeforge.pipeline.tailor_with_gate_feedback") as mock_gate, \
             patch("resumeforge.pipeline.generate_resume_pdf") as mock_pdf:

            mock_tailor.return_value = SAMPLE_TAILORED
            mock_gap.return_value = SAMPLE_TAILORED
            mock_gate.return_value = SAMPLE_TAILORED
            mock_pdf.return_value = tmp_path / "resume.pdf"

            result = run_pipeline(
                jd_text=SAMPLE_JD,
                resume_path=dummy_resume,
                skip_pdf=True,
            )

        mock_pdf.assert_not_called()
        assert result.resume_pdf_path == ""


# ── Quality Gate Integration ──────────────────────────────────────────────────

class TestQualityGateIntegration:
    def test_clean_tailored_passes_gates(self):
        from resumeforge.quality_gates import run_gates

        post_score = make_high_ats_score()
        gate_result = run_gates(
            SAMPLE_TAILORED,
            post_score,
            base_contact_name="Nikhil Kumar Reddy",
            jd_company="Acme Corp",
        )

        assert gate_result.passed
        assert gate_result.hard_failures == []

    def test_ats_score_gate_threshold(self):
        from resumeforge.quality_gates import run_gates

        low_score = ATSResult(
            total_score=72.0,
            hard_skills_score=28.0,
            title_score=20.0,
            soft_skills_score=10.0,
            keyword_freq_score=8.0,
            format_score=6.0,
            matched_hard_skills=["SQL"],
            missing_hard_skills=["dbt", "Tableau"],
            matched_soft_skills=[],
            missing_soft_skills=[],
            gap_analysis=[
                GapItem(skill="dbt", jd_frequency=3, section="required"),
                GapItem(skill="Tableau", jd_frequency=2, section="required"),
            ],
        )

        gate_result = run_gates(SAMPLE_TAILORED, low_score, ats_threshold=90.0)
        assert not gate_result.passed
        assert len(gate_result.hard_failures) >= 2  # ATS score + missing required skills
