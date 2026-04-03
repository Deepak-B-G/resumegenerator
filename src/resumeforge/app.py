"""
ResumeForge — Streamlit UI

Design:
  • Dark glassmorphism theme with zinc/slate palette
  • Left panel:  JD input + stored resume selector (no re-upload required)
  • Right panel: Live step-by-step progress → rich results
  • Sidebar:     Settings + upload-new-resume management
"""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import anthropic
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# ── Page config (must be first Streamlit call) ────────────────────────────────

st.set_page_config(
    page_title="ResumeForge",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────

st.markdown(
    """
    <style>
    /* ── Global ── */
    html, body, [class*="css"] { font-family: 'Inter', 'Segoe UI', sans-serif; }
    #MainMenu, footer, header { visibility: hidden; }

    /* ── Hero header ── */
    .rf-hero {
        background: linear-gradient(135deg, #0f2044 0%, #1a1040 50%, #0d1b2a 100%);
        border: 1px solid #2a3a5c;
        border-radius: 14px;
        padding: 1.8rem 2.2rem 1.4rem;
        margin-bottom: 1.4rem;
    }
    .rf-hero h1 {
        font-size: 2.4rem;
        font-weight: 800;
        background: linear-gradient(90deg, #60a5fa, #a78bfa, #34d399);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin: 0 0 0.2rem 0;
        line-height: 1.1;
    }
    .rf-hero p {
        color: #94a3b8;
        margin: 0;
        font-size: 0.95rem;
    }

    /* ── Score card ── */
    .score-card {
        background: linear-gradient(135deg, #1e293b, #0f172a);
        border: 1px solid #334155;
        border-radius: 12px;
        padding: 1.4rem 1rem;
        text-align: center;
    }
    .score-number {
        font-size: 3.2rem;
        font-weight: 800;
        line-height: 1;
    }
    .score-label {
        font-size: 0.78rem;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        margin-top: 0.3rem;
    }
    .score-delta {
        font-size: 1rem;
        font-weight: 600;
        margin-top: 0.4rem;
    }

    /* ── Info card ── */
    .rf-card {
        background: #1e293b;
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.75rem;
    }

    /* ── Gate badges ── */
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 0.78rem;
        font-weight: 600;
        margin: 2px 3px;
    }
    .badge-pass  { background: #064e3b; color: #6ee7b7; }
    .badge-fail  { background: #7f1d1d; color: #fca5a5; }
    .badge-warn  { background: #78350f; color: #fcd34d; }

    /* ── Skill chip ── */
    .skill-chip {
        display: inline-block;
        background: #1e3a5f;
        color: #93c5fd;
        border: 1px solid #2563eb44;
        border-radius: 6px;
        padding: 2px 9px;
        font-size: 0.78rem;
        margin: 2px 3px;
    }
    .skill-chip-miss {
        background: #3f1515;
        color: #fca5a5;
        border-color: #dc262644;
    }

    /* ── Section divider ── */
    .rf-divider {
        border: none;
        border-top: 1px solid #1e293b;
        margin: 1rem 0;
    }

    /* ── Forge button ── */
    div[data-testid="stButton"] > button[kind="primary"] {
        background: linear-gradient(135deg, #2563eb 0%, #7c3aed 100%) !important;
        color: white !important;
        border: none !important;
        border-radius: 10px !important;
        font-weight: 700 !important;
        font-size: 1.05rem !important;
        padding: 0.7rem 1.5rem !important;
        letter-spacing: 0.03em;
        transition: all 0.2s ease !important;
        box-shadow: 0 4px 14px rgba(79, 70, 229, 0.35) !important;
    }
    div[data-testid="stButton"] > button[kind="primary"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(79, 70, 229, 0.55) !important;
    }

    /* ── Sidebar styling ── */
    section[data-testid="stSidebar"] {
        background: #0f172a !important;
        border-right: 1px solid #1e293b;
    }
    section[data-testid="stSidebar"] .stSelectbox label,
    section[data-testid="stSidebar"] .stSlider label,
    section[data-testid="stSidebar"] .stToggle label {
        color: #94a3b8 !important;
        font-size: 0.85rem;
        font-weight: 500;
    }

    /* ── Progress bar colors ── */
    .stProgress > div > div { border-radius: 4px; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _hash(data: str | bytes) -> str:
    raw = data.encode() if isinstance(data, str) else data
    return hashlib.md5(raw).hexdigest()


def _base_resumes_dir() -> Path:
    """Return the base_resumes/ directory relative to project root."""
    here = Path(__file__).resolve()
    for parent in [here, *here.parents]:
        if (parent / "pyproject.toml").exists():
            return parent / "base_resumes"
    return Path("base_resumes")


def _list_resumes() -> list[Path]:
    d = _base_resumes_dir()
    if not d.exists():
        return []
    return sorted(d.glob("*.pdf"))


def _friendly_name(path: Path) -> str:
    return path.stem.replace("_", " ").replace("-", " ").title()


def _score_color(score: float) -> str:
    if score >= 90:
        return "#34d399"   # green
    if score >= 75:
        return "#fbbf24"   # amber
    return "#f87171"       # red


# ── Session State Defaults ────────────────────────────────────────────────────

DEFAULTS: dict = {
    "result": None,
    "error": None,
    "last_jd_hash": "",
    "last_resume_hash": "",
}
for k, v in DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("### ⚙️ Settings")

    ats_threshold = st.slider(
        "ATS Score Threshold",
        min_value=75, max_value=100, value=94, step=1,
        help="Minimum ATS score before retry. Target is 94%+.",
    )
    skip_cover = st.toggle("Skip Cover Letter", value=False)
    show_gap   = st.toggle("Show Gap Analysis", value=True)

    st.markdown("---")
    st.markdown("### 📁 Manage Resumes")

    resume_files = _list_resumes()
    if resume_files:
        st.caption(f"{len(resume_files)} resume(s) stored")

    with st.expander("➕ Upload & Save New Resume", expanded=len(resume_files) == 0):
        new_file = st.file_uploader(
            "PDF file", type=["pdf"], key="sidebar_uploader",
            label_visibility="collapsed",
        )
        new_name = st.text_input(
            "Save as filename", placeholder="base_swe.pdf",
            help="Must end in .pdf",
        )
        if st.button("Save Resume", type="secondary", use_container_width=True):
            if new_file and new_name:
                if not new_name.endswith(".pdf"):
                    new_name += ".pdf"
                save_dir = _base_resumes_dir()
                save_dir.mkdir(exist_ok=True)
                (save_dir / new_name).write_bytes(new_file.read())
                st.success(f"Saved `{new_name}`")
                st.rerun()
            else:
                st.warning("Choose a file and enter a name.")

    st.markdown("---")
    st.caption("ResumeForge v0.1.0")


# ── Hero Header ───────────────────────────────────────────────────────────────

st.markdown(
    """
    <div class="rf-hero">
        <h1>⚡ ResumeForge</h1>
        <p>ATS-optimized resume tailoring · Replaces Jobscan / Huntr · Powered by Claude</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Main layout ───────────────────────────────────────────────────────────────

col_left, col_right = st.columns([1, 1], gap="large")

# ─────────────────────── LEFT PANEL ──────────────────────────────────────────

with col_left:

    # ── Resume selector ───────────────────────────────────────────────────────
    st.markdown("#### 📄 Base Resume")

    resume_files = _list_resumes()
    resume_bytes: bytes | None = None
    selected_resume_path: Path | None = None

    if resume_files:
        options = {_friendly_name(p): p for p in resume_files}
        chosen_label = st.selectbox(
            "Select resume",
            options=list(options.keys()),
            label_visibility="collapsed",
        )
        selected_resume_path = options[chosen_label]
        resume_bytes = selected_resume_path.read_bytes()

        st.caption(f"📂 `{selected_resume_path.name}` — "
                   f"{len(resume_bytes) / 1024:.0f} KB  ·  "
                   "Add more via **Manage Resumes** in the sidebar")
    else:
        st.info(
            "No resumes stored yet. Upload one using **➕ Upload & Save New Resume** "
            "in the sidebar.",
            icon="📭",
        )

    st.markdown("<div class='rf-divider'></div>", unsafe_allow_html=True)

    # ── Job Description ───────────────────────────────────────────────────────
    st.markdown("#### 📋 Job Description")
    jd_text = st.text_area(
        "Paste JD",
        height=340,
        placeholder=(
            "Paste the full job description here...\n\n"
            "Works with LinkedIn, Greenhouse, Lever, Workday, or plain text."
        ),
        label_visibility="collapsed",
    )

    ready = bool(jd_text.strip() and resume_bytes)

    forge_btn = st.button(
        "⚡ Forge Resume",
        type="primary",
        disabled=not ready,
        use_container_width=True,
    )

    if not ready and not jd_text.strip():
        st.caption("Paste a job description above to enable Forge.")

# ─────────────────────── RIGHT PANEL ─────────────────────────────────────────

with col_right:
    st.markdown("#### 📊 Results")

    inputs_changed = (
        _hash(jd_text) != st.session_state.last_jd_hash
        or _hash(resume_bytes or b"") != st.session_state.last_resume_hash
    )

    # ── Forge button handler ──────────────────────────────────────────────────
    if forge_btn and ready:
        if not inputs_changed:
            st.info("Inputs unchanged — showing cached results.")
        else:
            # Reset previous results
            st.session_state.result = None
            st.session_state.error = None
            st.session_state.last_jd_hash = _hash(jd_text)
            st.session_state.last_resume_hash = _hash(resume_bytes or b"")

            # Write resume to temp file
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(resume_bytes)
                tmp_path = Path(tmp.name)

            try:
                # ── Import pipeline steps (deferred to avoid slow startup) ──
                from resumeforge.ats_scorer import score as ats_score
                from resumeforge.cover_letter import generate_cover_letter
                from resumeforge.jd_parser import parse_jd
                from resumeforge.keyword_replacer import apply_keyword_replacements
                from resumeforge.models import PipelineResult
                from resumeforge.pdf_generator import (
                    generate_cover_letter_pdf,
                    generate_resume_pdf,
                    verify_pdf,
                )
                from resumeforge.quality_gates import run_gates
                from resumeforge.resume_parser import parse_resume
                from resumeforge.tailor import (
                    tailor_resume,
                    tailor_with_gap_feedback,
                    tailor_with_gate_feedback,
                )

                client = anthropic.Anthropic()
                MAX_ATS_RETRIES = 3
                MAX_GATE_RETRIES = 2

                with st.status("⚡ Forging your resume...", expanded=True) as status:

                    # Step 1 — Parse JD
                    status.write("📋 Parsing job description...")
                    jd = parse_jd(jd_text)
                    status.write(
                        f"✅ JD parsed — **{jd.title}** at **{jd.company}**  "
                        f"({len(jd.required_hard_skills)} required skills)"
                    )

                    # Step 2 — Parse resume
                    status.write("📄 Parsing base resume...")
                    base_resume = parse_resume(tmp_path)
                    status.write(f"✅ Resume parsed — **{base_resume.contact.name}**")

                    # Step 3 — Pre-score
                    status.write("📊 Computing pre-tailoring ATS score...")
                    pre_score = ats_score(base_resume, jd)
                    status.write(
                        f"📊 Pre-score: **{pre_score.total_score:.0f}/100**  ·  "
                        f"{len(pre_score.missing_hard_skills)} skill gap(s)"
                    )

                    # Step 4-5 — Claude tailoring
                    status.write("✨ Tailoring resume with Claude AI...")
                    tailored = tailor_resume(base_resume, jd, pre_score, client=client)
                    status.write("✅ Claude tailoring complete")

                    # Step 4b — Deterministic keyword replacement
                    status.write("🔑 Applying exact keyword optimizations...")
                    tailored = apply_keyword_replacements(tailored, jd, pre_score)
                    status.write("✅ Keyword replacements applied")

                    # Step 6 — ATS re-score + retry loop
                    status.write("📊 Re-scoring tailored resume...")
                    post_score = ats_score(tailored, jd)
                    status.write(
                        f"📊 Post-score: **{post_score.total_score:.0f}/100**"
                    )

                    ats_retries = 0
                    while (
                        post_score.total_score < ats_threshold
                        and ats_retries < MAX_ATS_RETRIES
                    ):
                        ats_retries += 1
                        status.write(
                            f"🔄 Score **{post_score.total_score:.0f}** < {ats_threshold} "
                            f"— gap retry {ats_retries}/{MAX_ATS_RETRIES}..."
                        )
                        tailored = tailor_with_gap_feedback(
                            base_resume, jd, tailored, post_score, client=client
                        )
                        tailored = apply_keyword_replacements(tailored, jd, post_score)
                        post_score = ats_score(tailored, jd)
                        status.write(
                            f"📊 Retry {ats_retries} score: **{post_score.total_score:.0f}/100**"
                        )

                    # Step 7 — Quality gates + retry loop
                    status.write("✅ Running quality gates...")
                    gate_result = run_gates(
                        tailored, post_score,
                        base_contact_name=base_resume.contact.name,
                        jd_company=jd.company,
                        ats_threshold=float(ats_threshold),
                        expected_experience_count=len(base_resume.experience),
                    )

                    gate_retries = 0
                    while not gate_result.passed and gate_retries < MAX_GATE_RETRIES:
                        gate_retries += 1
                        status.write(
                            f"🔄 Fixing {len(gate_result.hard_failures)} gate failure(s) "
                            f"— retry {gate_retries}/{MAX_GATE_RETRIES}..."
                        )
                        tailored = tailor_with_gate_feedback(
                            base_resume, jd, tailored,
                            gate_result.hard_failures, client=client,
                        )
                        post_score = ats_score(tailored, jd)
                        gate_result = run_gates(
                            tailored, post_score,
                            base_contact_name=base_resume.contact.name,
                            jd_company=jd.company,
                            ats_threshold=float(ats_threshold),
                            expected_experience_count=len(base_resume.experience),
                        )

                    if gate_result.passed:
                        status.write("✅ All quality gates passed")
                    else:
                        status.write(
                            f"⚠️ {len(gate_result.hard_failures)} gate(s) still failing — "
                            "proceeding with warnings"
                        )

                    # Step 8 — PDF generation
                    resume_pdf_path = ""
                    cover_letter_pdf_path = ""

                    status.write("📄 Generating resume PDF...")
                    resume_pdf = generate_resume_pdf(tailored)

                    # Re-run gates with PDF for margin checks
                    gate_result = run_gates(
                        tailored, post_score,
                        base_contact_name=base_resume.contact.name,
                        jd_company=jd.company,
                        pdf_path=resume_pdf,
                        ats_threshold=float(ats_threshold),
                        expected_experience_count=len(base_resume.experience),
                    )

                    # Step 9 — Verify
                    try:
                        margin_info = verify_pdf(resume_pdf)
                        status.write(
                            f"✅ PDF verified — 1 page, "
                            f"margins {margin_info['top_pt']}pt / {margin_info['bottom_pt']}pt"
                        )
                    except ValueError as exc:
                        status.write(f"⚠️ PDF verification: {exc}")

                    resume_pdf_path = str(resume_pdf)

                    if not skip_cover:
                        status.write("📝 Generating cover letter...")
                        cover_text = generate_cover_letter(tailored, jd, client=client)
                        cover_pdf = generate_cover_letter_pdf(
                            cover_text, tailored.contact.name
                        )
                        cover_letter_pdf_path = str(cover_pdf)
                        status.write("✅ Cover letter generated")

                    status.update(label="✅ Resume forged successfully!", state="complete")

                # Build and cache result
                st.session_state.result = PipelineResult(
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

            except Exception as exc:
                st.session_state.error = str(exc)
            finally:
                tmp_path.unlink(missing_ok=True)

            st.rerun()

    # ── Error display ─────────────────────────────────────────────────────────
    if st.session_state.error:
        st.error(f"**Pipeline error:** {st.session_state.error}")

    # ── Empty state ───────────────────────────────────────────────────────────
    if st.session_state.result is None and not st.session_state.error:
        st.markdown(
            """
            <div style="
                border: 1px dashed #334155;
                border-radius: 12px;
                padding: 3rem 2rem;
                text-align: center;
                color: #475569;
                margin-top: 1rem;
            ">
                <div style="font-size: 2.5rem; margin-bottom: 0.5rem;">⚡</div>
                <div style="font-size: 1rem; font-weight: 600; color: #64748b;">
                    Ready to forge
                </div>
                <div style="font-size: 0.85rem; margin-top: 0.4rem;">
                    Paste a job description and click <strong>⚡ Forge Resume</strong>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Results display ───────────────────────────────────────────────────────
    if st.session_state.result:
        r = st.session_state.result
        pre = r.pre_score
        post = r.post_score
        gr = r.gate_result

        # ── Score cards ──────────────────────────────────────────────────────
        c1, c2, c3 = st.columns(3)

        pre_color  = _score_color(pre.total_score)
        post_color = _score_color(post.total_score)
        delta      = post.total_score - pre.total_score
        delta_str  = f"+{delta:.0f}" if delta >= 0 else f"{delta:.0f}"
        delta_clr  = "#34d399" if delta >= 0 else "#f87171"

        with c1:
            st.markdown(
                f"""
                <div class="score-card">
                    <div class="score-label">Before</div>
                    <div class="score-number" style="color:{pre_color}">
                        {pre.total_score:.0f}
                    </div>
                    <div class="score-label">/ 100</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f"""
                <div class="score-card">
                    <div class="score-label">After</div>
                    <div class="score-number" style="color:{post_color}">
                        {post.total_score:.0f}
                    </div>
                    <div class="score-label">/ 100</div>
                    <div class="score-delta" style="color:{delta_clr}">{delta_str} pts</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c3:
            gate_clr = "#34d399" if gr.passed else "#f87171"
            gate_lbl = "All Passed" if gr.passed else f"{len(gr.hard_failures)} Failed"
            retry_lbl = f"{r.retry_count} retr{'y' if r.retry_count == 1 else 'ies'}"
            st.markdown(
                f"""
                <div class="score-card">
                    <div class="score-label">Quality Gates</div>
                    <div class="score-number" style="color:{gate_clr}; font-size:1.6rem; margin-top:0.5rem">
                        {gate_lbl}
                    </div>
                    <div class="score-label" style="margin-top:0.4rem">{retry_lbl}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("<div class='rf-divider'></div>", unsafe_allow_html=True)

        # ── Tabs ──────────────────────────────────────────────────────────────
        tab_dl, tab_breakdown, tab_gap, tab_jd = st.tabs(
            ["📥 Downloads", "📊 Score Breakdown", "🎯 Gap Analysis", "📋 JD Info"]
        )

        # Downloads tab
        with tab_dl:
            dl1, dl2 = st.columns(2)
            if r.resume_pdf_path and Path(r.resume_pdf_path).exists():
                with open(r.resume_pdf_path, "rb") as f:
                    dl1.download_button(
                        label="📄 Resume PDF",
                        data=f.read(),
                        file_name=f"Nikhil_Reddy_{r.jd.title.replace(' ', '_')}_{r.jd.company.replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                        type="primary",
                    )
            else:
                dl1.info("Resume PDF not generated.")

            if r.cover_letter_pdf_path and Path(r.cover_letter_pdf_path).exists():
                with open(r.cover_letter_pdf_path, "rb") as f:
                    dl2.download_button(
                        label="📝 Cover Letter",
                        data=f.read(),
                        file_name=f"Nikhil_Reddy_CoverLetter_{r.jd.title.replace(' ', '_')}_{r.jd.company.replace(' ', '_')}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )
            elif skip_cover:
                dl2.caption("Cover letter skipped.")
            else:
                dl2.info("Cover letter not generated.")

            # Soft warnings
            if gr.soft_warnings:
                st.markdown("**⚠️ Soft warnings:**")
                for w in gr.soft_warnings:
                    st.caption(f"• {w}")

            # Hard failures (if any)
            if not gr.passed:
                st.error(f"**{len(gr.hard_failures)} hard gate(s) failed:**")
                for f_ in gr.hard_failures:
                    st.markdown(f"- {f_}")

        # Score breakdown tab
        with tab_breakdown:
            bars = [
                ("Hard Skills",   post.hard_skills_score,   40),
                ("Job Title",     post.title_score,          25),
                ("Soft Skills",   post.soft_skills_score,   15),
                ("Keyword Freq",  post.keyword_freq_score,  10),
                ("Format",        post.format_score,        10),
            ]
            for label, val, max_val in bars:
                pct = val / max_val if max_val else 0
                color = _score_color(pct * 100)
                st.markdown(
                    f"**{label}** &nbsp; "
                    f"<span style='color:{color};font-weight:700'>{val:.1f}</span>"
                    f"<span style='color:#475569'>/{max_val}</span>",
                    unsafe_allow_html=True,
                )
                st.progress(pct)

            # Matched skills
            if post.matched_hard_skills:
                st.markdown("**✅ Matched skills:**")
                chips = "".join(
                    f"<span class='skill-chip'>{s}</span>"
                    for s in post.matched_hard_skills[:20]
                )
                st.markdown(chips, unsafe_allow_html=True)

        # Gap analysis tab
        with tab_gap:
            if not show_gap:
                st.caption("Enable **Show Gap Analysis** in the sidebar to see details.")
            elif post.missing_hard_skills:
                st.markdown(
                    f"**{len(post.missing_hard_skills)} skill(s) still missing** "
                    f"after tailoring:"
                )
                chips = "".join(
                    f"<span class='skill-chip skill-chip-miss'>{g.skill} "
                    f"<span style='opacity:0.6'>×{g.jd_frequency}</span></span>"
                    for g in post.gap_analysis[:20]
                )
                st.markdown(chips, unsafe_allow_html=True)

                if post.total_score >= ats_threshold:
                    st.success(
                        f"ATS score {post.total_score:.0f} ≥ threshold {ats_threshold} "
                        "— these are preferred/low-priority skills."
                    )
            else:
                st.success("🎯 No skill gaps — all JD skills matched!")

        # JD Info tab
        with tab_jd:
            jd = r.jd
            st.markdown(
                f"""
                <div class="rf-card">
                    <strong>{jd.title}</strong> · {jd.company}<br>
                    <span style="color:#64748b; font-size:0.85rem">{jd.location}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if jd.required_hard_skills:
                st.markdown("**Required skills:**")
                chips = "".join(
                    f"<span class='skill-chip'>{s}</span>"
                    for s in jd.required_hard_skills[:16]
                )
                st.markdown(chips, unsafe_allow_html=True)
            if jd.preferred_hard_skills:
                st.markdown("**Preferred skills:**")
                chips = "".join(
                    f"<span class='skill-chip'>{s}</span>"
                    for s in jd.preferred_hard_skills[:12]
                )
                st.markdown(chips, unsafe_allow_html=True)
