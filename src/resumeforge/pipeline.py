"""
Main pipeline orchestrator — 9-step end-to-end execution.

Steps:
  1. Parse JD
  2. Parse base resume
  3. ATS pre-score
  4. Load RESUME_RULES.md (fresh read)
  5. Claude API tailoring
  6. ATS re-score (loop up to 3x if < threshold)
  7. Quality gates (loop up to 2x if hard failures)
  8. PDF generation (resume + cover letter)
  9. pdfplumber verification + final score
"""

from __future__ import annotations

from pathlib import Path

import anthropic
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from .ats_scorer import score
from .cover_letter import generate_cover_letter
from .jd_parser import parse_jd
from .keyword_replacer import apply_keyword_replacements
from .models import ATSResult, PipelineResult, TailoredResume
from .pdf_generator import generate_cover_letter_pdf, generate_resume_pdf, verify_pdf
from .quality_gates import run_gates
from .resume_parser import parse_resume
from .tailor import tailor_resume, tailor_with_gap_feedback, tailor_with_gate_feedback
from .utils import log, token_usage

load_dotenv()

console = Console()

ATS_THRESHOLD = 90.0
MAX_ATS_RETRIES = 3
MAX_GATE_RETRIES = 2


def run_pipeline(
    jd_text: str,
    resume_path: str | Path,
    ats_threshold: float = ATS_THRESHOLD,
    skip_pdf: bool = False,
    skip_cover_letter: bool = False,
) -> PipelineResult:
    """
    Execute the full 9-step pipeline.

    Args:
        jd_text:           Raw job description text (paste or file content)
        resume_path:       Path to base resume PDF
        ats_threshold:     Minimum ATS score to accept (default 90)
        skip_pdf:          Skip PDF generation (score-only mode)
        skip_cover_letter: Skip cover letter generation
    """
    client = anthropic.Anthropic()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
        transient=True,
    ) as progress:

        # ── Step 1: Parse JD ──────────────────────────────────────────────────
        task = progress.add_task("Step 1/9 — Parsing job description...", total=None)
        jd = parse_jd(jd_text)
        progress.remove_task(task)

        # ── Step 2: Parse base resume ─────────────────────────────────────────
        task = progress.add_task("Step 2/9 — Parsing base resume...", total=None)
        base_resume = parse_resume(resume_path)
        progress.remove_task(task)

        # ── Step 3: ATS pre-score ─────────────────────────────────────────────
        task = progress.add_task("Step 3/9 — Computing pre-tailoring ATS score...", total=None)
        pre_score = score(base_resume, jd)
        progress.remove_task(task)

        console.print(f"[yellow]Pre-score: {pre_score.total_score:.1f}/100[/yellow]")
        if pre_score.missing_hard_skills:
            console.print(f"  Missing skills: {', '.join(pre_score.missing_hard_skills[:8])}")

        # ── Steps 4+5: Load rules + Claude tailoring ───────────────────────────
        task = progress.add_task("Step 4-5/9 — Tailoring resume with Claude...", total=None)
        tailored = tailor_resume(base_resume, jd, pre_score, client=client)
        progress.remove_task(task)

        # ── Step 4b: Deterministic keyword replacement (zero LLM calls) ───────
        task = progress.add_task("Step 4b/9 — Applying keyword optimizations...", total=None)
        tailored = apply_keyword_replacements(tailored, jd, pre_score)
        progress.remove_task(task)

        # ── Step 6: ATS re-score with retry loop ──────────────────────────────
        task = progress.add_task("Step 6/9 — Re-scoring tailored resume...", total=None)
        post_score = score(tailored, jd)
        progress.remove_task(task)

        ats_retries = 0
        while post_score.total_score < ats_threshold and ats_retries < MAX_ATS_RETRIES:
            ats_retries += 1
            console.print(
                f"[yellow]ATS score {post_score.total_score:.1f} < {ats_threshold}. "
                f"Gap retry {ats_retries}/{MAX_ATS_RETRIES}...[/yellow]"
            )
            task = progress.add_task(
                f"Step 6/9 — Gap retry {ats_retries}/{MAX_ATS_RETRIES}...", total=None
            )
            tailored = tailor_with_gap_feedback(base_resume, jd, tailored, post_score, client=client)
            tailored = apply_keyword_replacements(tailored, jd, post_score)
            post_score = score(tailored, jd)
            progress.remove_task(task)

        console.print(
            f"[{'green' if post_score.total_score >= ats_threshold else 'red'}]"
            f"Post-score: {post_score.total_score:.1f}/100[/]"
        )

        # ── Step 7: Quality gates with retry loop ─────────────────────────────
        task = progress.add_task("Step 7/9 — Running quality gates...", total=None)
        gate_result = run_gates(
            tailored,
            post_score,
            base_contact_name=base_resume.contact.name,
            jd_company=jd.company,
            pdf_path=None,  # PDF not built yet
            ats_threshold=ats_threshold,
            expected_experience_count=len(base_resume.experience),
        )
        progress.remove_task(task)

        gate_retries = 0
        while not gate_result.passed and gate_retries < MAX_GATE_RETRIES:
            gate_retries += 1
            console.print(
                f"[yellow]Gate failures ({len(gate_result.hard_failures)}). "
                f"Gate retry {gate_retries}/{MAX_GATE_RETRIES}...[/yellow]"
            )
            task = progress.add_task(
                f"Step 7/9 — Gate retry {gate_retries}/{MAX_GATE_RETRIES}...", total=None
            )
            tailored = tailor_with_gate_feedback(
                base_resume, jd, tailored, gate_result.hard_failures, client=client
            )
            post_score = score(tailored, jd)
            gate_result = run_gates(
                tailored, post_score,
                base_contact_name=base_resume.contact.name,
                jd_company=jd.company,
                expected_experience_count=len(base_resume.experience),
            )
            progress.remove_task(task)

        if not gate_result.passed:
            console.print(
                f"[red]Warning: {len(gate_result.hard_failures)} hard gate(s) still failing "
                f"after {MAX_GATE_RETRIES} retries. Proceeding with warnings.[/red]"
            )

        # ── Step 8+9: PDF generation ──────────────────────────────────────────
        resume_pdf_path = ""
        cover_letter_pdf_path = ""

        if not skip_pdf:
            task = progress.add_task("Step 8/9 — Generating resume PDF...", total=None)
            resume_pdf = generate_resume_pdf(tailored)
            progress.remove_task(task)

            # Re-run soft gates with PDF path for margin check
            gate_result = run_gates(
                tailored, post_score,
                base_contact_name=base_resume.contact.name,
                jd_company=jd.company,
                pdf_path=resume_pdf,
                ats_threshold=ats_threshold,
                expected_experience_count=len(base_resume.experience),
            )

            # Step 9: Verify PDF
            task = progress.add_task("Step 9/9 — Verifying PDF...", total=None)
            try:
                margin_info = verify_pdf(resume_pdf)
                console.print(
                    f"[green]Resume PDF OK: 1 page, "
                    f"top={margin_info['top_pt']}pt, "
                    f"bottom={margin_info['bottom_pt']}pt, "
                    f"diff={margin_info['tb_diff_pt']}pt[/green]"
                )
            except ValueError as exc:
                console.print(f"[red]PDF verification failed: {exc}[/red]")
            progress.remove_task(task)

            resume_pdf_path = str(resume_pdf)

            if not skip_cover_letter:
                task = progress.add_task("Step 8b/9 — Generating cover letter...", total=None)
                cover_text = generate_cover_letter(tailored, jd, client=client)
                cover_pdf = generate_cover_letter_pdf(cover_text, tailored.contact.name)
                cover_letter_pdf_path = str(cover_pdf)
                progress.remove_task(task)

    # Print token usage summary
    console.print(f"\n[dim]{token_usage.summary()}[/dim]")

    return PipelineResult(
        jd=jd,
        base_resume=base_resume,
        pre_score=pre_score,
        tailored_resume=tailored,
        post_score=post_score,
        gate_result=gate_result,
        resume_pdf_path=resume_pdf_path,
        cover_letter_pdf_path=cover_letter_pdf_path,
        retry_count=ats_retries + gate_retries,
    )
