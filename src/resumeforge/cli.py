"""Typer CLI — three commands: tailor, score, serve."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(
    name="resumeforge",
    help="ATS-optimized resume tailoring engine. Replaces Jobscan/Huntr.",
    add_completion=False,
)
console = Console()


@app.command()
def tailor(
    jd: str = typer.Option(..., "--jd", help="Job description text or path to a .txt file"),
    resume: Path = typer.Option(..., "--resume", help="Path to base resume PDF", exists=True),
    threshold: float = typer.Option(90.0, "--threshold", help="Minimum ATS score (default 90)"),
    no_cover: bool = typer.Option(False, "--no-cover", help="Skip cover letter generation"),
    no_pdf: bool = typer.Option(False, "--no-pdf", help="Skip PDF generation (outputs scores only)"),
) -> None:
    """
    Full pipeline: parse JD + resume, score, tailor, validate, generate PDFs.

    Example:
      resumeforge tailor --jd "paste JD here" --resume base_resumes/base_da.pdf
      resumeforge tailor --jd jd.txt --resume base_resumes/base_ds.pdf
    """
    from resumeforge.pipeline import run_pipeline

    # Accept JD as file path or raw text
    jd_text = jd
    if Path(jd).exists():
        jd_text = Path(jd).read_text(encoding="utf-8")
        console.print(f"[dim]JD loaded from: {jd}[/dim]")

    console.print("\n[bold blue]ResumeForge — Starting pipeline[/bold blue]\n")

    result = run_pipeline(
        jd_text=jd_text,
        resume_path=resume,
        ats_threshold=threshold,
        skip_pdf=no_pdf,
        skip_cover_letter=no_cover,
    )

    _print_result_summary(result)


@app.command()
def score_cmd(
    jd: str = typer.Option(..., "--jd", help="Job description text or path to a .txt file"),
    resume: Path = typer.Option(..., "--resume", help="Path to resume PDF", exists=True),
) -> None:
    """
    Score-only mode: parse JD + resume, run ATS scorer, print results.
    No Claude API calls, no PDF generation.

    Example:
      resumeforge score --jd "paste JD here" --resume base_resumes/base_da.pdf
    """
    from resumeforge.ats_scorer import score as ats_score
    from resumeforge.jd_parser import parse_jd
    from resumeforge.resume_parser import parse_resume

    jd_text = jd
    if Path(jd).exists():
        jd_text = Path(jd).read_text(encoding="utf-8")

    console.print("\n[bold blue]ResumeForge — Score-only mode[/bold blue]\n")

    jd_data = parse_jd(jd_text)
    resume_data = parse_resume(resume)
    result = ats_score(resume_data, jd_data)

    _print_score_table(result, jd_data.title, resume.name)


@app.command()
def serve(
    port: int = typer.Option(8501, "--port", help="Streamlit port (default 8501)"),
) -> None:
    """
    Launch the Streamlit web UI.

    Example:
      resumeforge serve
      resumeforge serve --port 8502
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    app_path = Path(__file__).parent / "app.py"
    src_path = Path(__file__).parent.parent  # src/
    env = {**os.environ, "PYTHONPATH": str(src_path)}

    console.print(f"\n[bold blue]Launching Streamlit UI on port {port}...[/bold blue]")
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(app_path), "--server.port", str(port)],
        env=env,
        check=True,
    )


# ── Output Helpers ─────────────────────────────────────────────────────────────

def _print_score_table(result, jd_title: str, resume_name: str) -> None:
    table = Table(title=f"ATS Score — {jd_title} vs {resume_name}", show_header=True)
    table.add_column("Component", style="cyan")
    table.add_column("Score", justify="right")
    table.add_column("Max", justify="right")

    table.add_row("Hard Skills", f"{result.hard_skills_score:.1f}", "40")
    table.add_row("Job Title", f"{result.title_score:.1f}", "25")
    table.add_row("Soft Skills", f"{result.soft_skills_score:.1f}", "15")
    table.add_row("Keyword Frequency", f"{result.keyword_freq_score:.1f}", "10")
    table.add_row("Format", f"{result.format_score:.1f}", "10")
    table.add_row("[bold]TOTAL[/bold]", f"[bold]{result.total_score:.1f}[/bold]", "[bold]100[/bold]")

    console.print(table)

    if result.matched_hard_skills:
        console.print(f"\n[green]Matched: {', '.join(result.matched_hard_skills[:10])}[/green]")
    if result.missing_hard_skills:
        console.print(f"[red]Missing: {', '.join(result.missing_hard_skills[:10])}[/red]")


def _print_result_summary(result) -> None:
    console.print("\n[bold]── Pipeline Complete ──[/bold]")

    _print_score_table(result.post_score, result.jd.title, result.base_resume.contact.name)

    if result.gate_result.passed:
        console.print("\n[green]✓ All quality gates passed[/green]")
    else:
        console.print(f"\n[red]✗ {len(result.gate_result.hard_failures)} gate(s) failed:[/red]")
        for f in result.gate_result.hard_failures:
            console.print(f"  [red]• {f}[/red]")

    if result.gate_result.soft_warnings:
        for w in result.gate_result.soft_warnings:
            console.print(f"  [yellow]⚠ {w}[/yellow]")

    if result.resume_pdf_path:
        console.print(f"\n[bold green]Resume PDF:[/bold green]  {result.resume_pdf_path}")
    if result.cover_letter_pdf_path:
        console.print(f"[bold green]Cover Letter:[/bold green] {result.cover_letter_pdf_path}")

    console.print(f"\nRetries used: {result.retry_count}")


# Register score command under the name "score"
app.command(name="score")(score_cmd)

if __name__ == "__main__":
    app()
