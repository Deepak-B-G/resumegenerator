"""
PDF Generation Pipeline.

Resume:    Claude JSON → Node.js docx → LibreOffice → pdfplumber verify + spacing fill loop
Cover:     plain text → python-docx → LibreOffice → pdfplumber verify
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pdfplumber
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

from .models import TailoredResume
from .utils import log, output_dir, project_root

# ── Spacing Constants (starting values — fill algorithm adjusts these) ─────────

SPACING_DEFAULTS = {
    "RF_MARGIN_LR": "365760",    # 0.40 in EMU
    "RF_MARGIN_TB": "374400",    # 0.26 in EMU (equal top/bottom)
    "RF_SEC_BEFORE": "190",
    "RF_AFTER_RULE": "60",
    "RF_AFTER_BULLET": "28",
    "RF_AFTER_JOB": "180",
    "RF_AFTER_PROJ_TTL": "40",
    "RF_AFTER_SUMMARY": "120",
}

# Fill algorithm increments
FILL_INCREMENT = 10   # twips added to SEC_BEFORE and AFTER_JOB each iteration
MAX_FILL_ITERATIONS = 20

# Margin symmetry thresholds
MARGIN_DIFF_TARGET = 2.0   # pt — stop when abs(top-bottom) < this
MARGIN_DIFF_WARN   = 3.0   # pt — warn if diff exceeds this


# ── LibreOffice ────────────────────────────────────────────────────────────────

def _find_libreoffice() -> str:
    """Find LibreOffice binary path."""
    # Env override
    if path := os.environ.get("LIBREOFFICE_PATH"):
        return path

    candidates = [
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        "/usr/bin/soffice",
        "/usr/local/bin/soffice",
        shutil.which("soffice") or "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate

    raise FileNotFoundError(
        "LibreOffice not found. Install with: brew install --cask libreoffice"
    )


def _docx_to_pdf(docx_path: Path, output_folder: Path) -> Path:
    """Convert DOCX to PDF using LibreOffice headless."""
    libreoffice = _find_libreoffice()
    result = subprocess.run(
        [libreoffice, "--headless", "--convert-to", "pdf", "--outdir", str(output_folder), str(docx_path)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(f"LibreOffice conversion failed:\n{result.stderr}")

    pdf_path = output_folder / (docx_path.stem + ".pdf")
    if not pdf_path.exists():
        raise FileNotFoundError(f"Expected PDF not found at {pdf_path}")
    return pdf_path


# ── pdfplumber Margin Check ────────────────────────────────────────────────────

def _check_margins(pdf_path: Path) -> dict:
    """
    Measure actual content margins via pdfplumber.
    Returns dict with top_pt, bottom_pt, tb_diff_pt, pages, tb_pass.
    All values in PDF points (72/inch).
    """
    with pdfplumber.open(str(pdf_path)) as pdf:
        pages = len(pdf.pages)
        if pages == 0:
            return {"error": "Empty PDF", "pages": 0}

        page = pdf.pages[0]
        chars = page.chars
        if not chars:
            return {"error": "No characters on page 1", "pages": pages}

        min_y = min(c["top"] for c in chars)
        max_y = max(c["bottom"] for c in chars)
        top_margin = min_y
        bottom_margin = page.height - max_y
        diff = abs(top_margin - bottom_margin)

        return {
            "top_pt": round(top_margin, 1),
            "bottom_pt": round(bottom_margin, 1),
            "tb_diff_pt": round(diff, 1),
            "tb_pass": diff < MARGIN_DIFF_TARGET,
            "pages": pages,
        }


# ── Node.js DOCX Build ────────────────────────────────────────────────────────

def _build_docx(resume_json: dict, docx_path: Path, spacing: dict) -> None:
    """Write JSON to temp file, call Node.js builder."""
    scripts_dir = project_root() / "scripts"
    node_script = scripts_dir / "build_resume.mjs"

    if not node_script.exists():
        raise FileNotFoundError(f"Node.js builder not found: {node_script}")

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(resume_json, f, ensure_ascii=False, indent=2)
        json_tmp = Path(f.name)

    try:
        env = {**os.environ, **{k: str(v) for k, v in spacing.items()}}
        result = subprocess.run(
            ["node", str(node_script), str(json_tmp), str(docx_path)],
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Node.js docx build failed:\n{result.stderr}")
    finally:
        json_tmp.unlink(missing_ok=True)


# ── Spacing Fill Loop ──────────────────────────────────────────────────────────

def generate_resume_pdf(tailored: TailoredResume, filename: str = "resume") -> Path:
    """
    Full pipeline: TailoredResume → DOCX → PDF → verify margins → fill loop.

    Returns path to final PDF.
    """
    out_dir = output_dir()
    resume_json = json.loads(tailored.model_dump_json())
    spacing = dict(SPACING_DEFAULTS)

    for iteration in range(MAX_FILL_ITERATIONS + 1):
        docx_path = out_dir / f"{filename}.docx"
        pdf_path = out_dir / f"{filename}.pdf"

        log.info(f"PDF build iteration {iteration + 1}/{MAX_FILL_ITERATIONS + 1}")

        # Build DOCX
        _build_docx(resume_json, docx_path, spacing)

        # Convert to PDF
        _docx_to_pdf(docx_path, out_dir)

        # Check margins and page count
        margins = _check_margins(pdf_path)

        if "error" in margins:
            log.warning(f"Margin check error: {margins['error']}")
            break

        pages = margins["pages"]
        top = margins["top_pt"]
        bottom = margins["bottom_pt"]
        diff = margins["tb_diff_pt"]

        log.info(f"  Pages: {pages}, top={top}pt, bottom={bottom}pt, diff={diff}pt")

        # Hard check: single page
        if pages > 1:
            log.warning(
                f"PDF has {pages} pages. Reduce spacing. "
                "This may require trimming resume content."
            )
            # Decrease spacing to try to fit in 1 page
            spacing["RF_SEC_BEFORE"] = str(max(100, int(spacing["RF_SEC_BEFORE"]) - FILL_INCREMENT))
            spacing["RF_AFTER_JOB"] = str(max(60, int(spacing["RF_AFTER_JOB"]) - FILL_INCREMENT))
            continue

        # Check margin symmetry
        if margins["tb_pass"]:
            log.info(f"Margin symmetry OK (diff={diff}pt). Done.")
            break

        if iteration == MAX_FILL_ITERATIONS:
            log.warning(f"Spacing fill did not converge after {MAX_FILL_ITERATIONS} iterations. diff={diff}pt")
            break

        # Adjust: if bottom > top, increase spacing to push content up
        if bottom > top:
            spacing["RF_SEC_BEFORE"] = str(int(spacing["RF_SEC_BEFORE"]) + FILL_INCREMENT)
            spacing["RF_AFTER_JOB"] = str(int(spacing["RF_AFTER_JOB"]) + FILL_INCREMENT)
        else:
            # top > bottom — too much content pushing into bottom margin
            spacing["RF_SEC_BEFORE"] = str(max(80, int(spacing["RF_SEC_BEFORE"]) - FILL_INCREMENT))
            spacing["RF_AFTER_JOB"] = str(max(60, int(spacing["RF_AFTER_JOB"]) - FILL_INCREMENT))

    final_pdf = out_dir / f"{filename}.pdf"
    log.info(f"Resume PDF: {final_pdf}")
    return final_pdf


# ── Cover Letter PDF (python-docx) ─────────────────────────────────────────────

def generate_cover_letter_pdf(cover_text: str, contact_name: str, filename: str = "cover_letter") -> Path:
    """
    Build cover letter PDF via python-docx → LibreOffice.
    Cover letters have simpler spacing requirements — python-docx is sufficient.
    """
    out_dir = output_dir()
    docx_path = out_dir / f"{filename}.docx"
    pdf_path = out_dir / f"{filename}.pdf"

    doc = Document()

    # Set margins
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    # Set default font
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)

    # Write cover letter text
    paragraphs = cover_text.split("\n\n")
    for i, para_text in enumerate(paragraphs):
        para_text = para_text.strip()
        if not para_text:
            continue
        para = doc.add_paragraph(para_text)
        para.alignment = WD_ALIGN_PARAGRAPH.LEFT
        para_format = para.paragraph_format
        para_format.space_after = Pt(12)
        para_format.line_spacing = Pt(13)

    doc.save(str(docx_path))
    _docx_to_pdf(docx_path, out_dir)

    log.info(f"Cover letter PDF: {pdf_path}")
    return pdf_path


# ── Final Verification ────────────────────────────────────────────────────────

def verify_pdf(pdf_path: Path) -> dict:
    """
    Final verification of generated PDF.
    Returns margin stats and page count.
    Raises ValueError if page count != 1 for resumes.
    """
    margins = _check_margins(pdf_path)
    if margins.get("pages", 0) != 1:
        raise ValueError(
            f"Resume PDF has {margins.get('pages')} page(s) — must be exactly 1."
        )
    return margins
