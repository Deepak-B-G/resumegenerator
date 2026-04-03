# ResumeForge — CLAUDE.md

## What this is

ResumeForge is a self-hosted resume tailoring engine that takes a job description + base resume, runs a Jobscan-style ATS scoring algorithm, generates a tailored resume and cover letter via Claude API, enforces strict quality gates, and outputs single-page PDFs. It replaces $50/month tools like Jobscan/Huntr/Jobright while producing higher-quality output.

## Commands

```bash
uv run resumeforge tailor --jd "paste or filepath" --resume base_da.pdf   # Main pipeline
uv run resumeforge score --jd "paste" --resume output.pdf                 # Score-only mode
uv run resumeforge serve                                                   # Launch Streamlit UI
uv run pytest tests/ -v                                                    # Run all tests
uv run ruff check src/                                                     # Lint
uv run ruff format src/                                                    # Format
```

## Project structure

```
resumeforge/
├── CLAUDE.md                          # This file — read first, always
├── RESUME_RULES.md                    # Resume formatting/content rules — injected into every Claude API prompt
├── pyproject.toml                     # uv project config, all dependencies
├── .env                               # ANTHROPIC_API_KEY (never commit)
├── base_resumes/                      # User's base resume files (PDF or DOCX)
│   ├── base_da.pdf                    # Data Analyst version
│   ├── base_ds.pdf                    # Data Scientist version
│   └── base_aiml.pdf                  # AI/ML Engineer version
├── src/
│   └── resumeforge/
│       ├── __init__.py
│       ├── cli.py                     # Typer CLI entry point
│       ├── app.py                     # Streamlit UI
│       ├── pipeline.py                # Main orchestration: JD → score → tailor → validate → PDF
│       ├── jd_parser.py               # Extract structured data from job descriptions
│       ├── resume_parser.py           # Extract structured data from base resumes
│       ├── ats_scorer.py              # Jobscan-style ATS scoring engine (pure Python, no LLM)
│       ├── tailor.py                  # Claude API calls for resume tailoring
│       ├── cover_letter.py            # Claude API calls for cover letter generation
│       ├── pdf_generator.py           # python-docx → LibreOffice → pdfplumber pipeline
│       ├── quality_gates.py           # Post-generation validation checks
│       ├── skills_db.py               # Hard/soft skills dictionaries for ATS matching
│       └── utils.py                   # Shared helpers
├── templates/
│   ├── resume_template.docx           # Base DOCX template with correct margins/fonts
│   └── cover_letter_template.docx     # Cover letter DOCX template
├── tests/
│   ├── test_ats_scorer.py             # Unit tests for scoring algorithm
│   ├── test_quality_gates.py          # Unit tests for all quality gate checks
│   ├── test_jd_parser.py             # Unit tests for JD extraction
│   └── test_pipeline.py              # Integration tests for full pipeline
└── output/                            # Generated PDFs land here
```

## Architecture — the pipeline

Every run executes these steps in order. No step may be skipped.

```
JD text ──→ [1. JD Parser] ──→ structured JD JSON
                                    │
Base resume ──→ [2. Resume Parser] ──→ structured resume JSON
                                    │
                    ┌───────────────┘
                    ▼
            [3. ATS Scorer] ──→ pre-score + gap analysis
                    │
                    ▼
            [4. Load RESUME_RULES.md] ──→ rules text
                    │
                    ▼
            [5. Claude API Tailoring] ──→ tailored resume JSON
                    │
                    ▼
            [6. ATS Re-score] ──→ post-score
                    │
                    ├── if < 90%: loop back to step 5 with gap feedback (max 3 retries)
                    │
                    ▼
            [7. Quality Gates] ──→ pass/fail with reasons
                    │
                    ├── if fail: loop back to step 5 with failure reasons (max 2 retries)
                    │
                    ▼
            [8. PDF Generation] ──→ resume.pdf + cover_letter.pdf
                    │
                    ▼
            [9. pdfplumber Verification] ──→ margin check, page count, final score
```

## ATS scoring engine — how it works

The scorer in `ats_scorer.py` is pure Python with zero LLM calls. It mimics Jobscan's algorithm.

### Scoring weights (total = 100)

| Component | Weight | How it works |
|-----------|--------|-------------|
| Hard skills match | 40 | Extract tech skills from JD using skills_db + spaCy NER. Score = (matched / total_jd_skills) × 40. Exact string match required — "LangChain" ≠ "Langchain" |
| Job title match | 25 | Extract title from JD. Exact match in resume = 25, partial/synonym = 15, missing = 0 |
| Soft skills match | 15 | Same as hard skills but against soft skills dictionary. Score = (matched / total_jd_soft) × 15 |
| Keyword frequency | 10 | For JD keywords appearing 2+ times, check resume mentions ≥ 1. Penalize absent high-frequency terms |
| Format validation | 10 | Section headers present, date format consistent, no special chars that break ATS parsers |

### Skills matching rules

- Case-sensitive for acronyms: "AWS" must match "AWS" not "aws"
- Case-insensitive for multi-word: "machine learning" matches "Machine Learning"
- Exact phrase required: "data analysis" in JD does NOT match "data analytics" in resume
- Hyphenated variants: "e-commerce" matches "ecommerce" and "e commerce"
- Gap analysis output lists every missing skill with its JD frequency count

### Skills database (`skills_db.py`)

Two dictionaries:
- `HARD_SKILLS`: 2000+ technical terms by category (programming, cloud, ML/AI, databases, BI tools, etc.)
- `SOFT_SKILLS`: 200+ soft skill phrases (leadership, communication, cross-functional, stakeholder management, etc.)

Used for extraction AND categorization. Update when new tech terms emerge.

## Claude API integration rules

### Model and parameters
- Model: `claude-sonnet-4-6` for all tailoring and cover letter calls
- Temperature: 0.3 (low creativity, high consistency)
- Max tokens: 4096 for resume, 2048 for cover letter

### System prompt structure

Every tailoring call MUST assemble the system prompt in this order:

```
[1. RESUME_RULES.md content — read fresh from disk, injected verbatim]
[2. Role instruction — "You are an expert ATS-optimized resume writer..."]
[3. Gap analysis — missing skills list with JD frequency counts]
[4. Base resume content — structured JSON from resume parser]
[5. Job description — structured JSON from JD parser]
[6. Output format — JSON schema for tailored resume sections]
```

### Critical: always read RESUME_RULES.md fresh from disk

Before every Claude API call, read `RESUME_RULES.md` from disk. Never cache it in memory across runs. The user may edit rules between runs.

### Retry with targeted feedback

When ATS re-score < 90%:
1. Compute new gap (which specific skills still missing)
2. Send follow-up call: previous output + gap + "Incorporate these missing keywords naturally into existing bullets without adding new bullets or exceeding single page"
3. Max 3 retry cycles. Output with warning if still below threshold.

### Error handling
- Wrap every API call in try/except
- 429 rate limit: exponential backoff 2s → 4s → 8s
- 500/503 server error: retry up to 3 times
- Log token usage per call for cost tracking
- Never expose API key in logs or error messages

## Quality gates — every resume MUST pass ALL before output

Implemented in `quality_gates.py`. Run after tailoring, before PDF generation.

### Hard gates (block output if any fail)

| Gate | Rule | Verification |
|------|------|-------------|
| Single page | Exactly 1 PDF page | `len(pdfplumber.open(path).pages) == 1` |
| ATS score | ≥ 90% after tailoring | `ats_scorer.score(tailored, jd) >= 90` |
| Missing phrases | 0 hard skills from JD absent in resume | `gap_analysis.missing_hard_skills == []` |
| Em-dashes | 0 occurrences of — | `"—" not in full_text` |
| Bullet hyphens | No bullets starting with " - " | No lines matching `^\s*-\s` |
| Bullet length | Every bullet ≤ 220 plain-text characters | `all(len(b) <= 220 for b in bullets)` |
| Date lines | Job dates render on a single line | Verify in PDF char positions |
| Links | GitHub, LinkedIn, email are hyperlinks | Check DOCX hyperlink XML elements |

### Soft gates (output with warning flag)

| Gate | Rule | Threshold |
|------|------|-----------|
| Margin symmetry | Top ≈ bottom margin | `abs(top_pt - bottom_pt) < 3` |
| Bottom gap | No large blank at bottom | Bottom margin < 36pt (0.5in) |
| Word repetition | No word 5+ times across bullets | Per-word frequency check |
| Verb variety | First word of each bullet is unique | `len(set(first_words)) == len(first_words)` |

### Margin verification

```python
import pdfplumber

def verify_margins(pdf_path):
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        chars = page.chars
        if not chars:
            return {"error": "No characters found"}
        min_y = min(c['top'] for c in chars)
        max_y = max(c['bottom'] for c in chars)
        top_margin = min_y
        bottom_margin = page.height - max_y
        return {
            "top_pt": round(top_margin, 1),
            "bottom_pt": round(bottom_margin, 1),
            "tb_diff_pt": round(abs(top_margin - bottom_margin), 1),
            "tb_pass": abs(top_margin - bottom_margin) < 3,
            "pages": len(pdf.pages),
        }
```

## PDF generation pipeline

### Resume PDF (Node.js docx → LibreOffice → pdfplumber)

1. Claude API returns tailored content as structured JSON
2. Node.js script builds DOCX using `docx` npm library with precise spacing constants
3. LibreOffice headless converts DOCX → PDF
4. pdfplumber verifies: page count, margin symmetry, content bounds
5. If top-bottom diff > 3pt: adjust spacing constants, regenerate

### Cover letter PDF (python-docx → LibreOffice → pdfplumber)

Same conversion pipeline but simpler template. python-docx is fine here since cover letters have less spacing precision requirements.

### Proven spacing constants

```javascript
// Margins (EMUs: 1 inch = 914400)
const MARGIN_LR = 365760;  // 0.40 inches
const MARGIN_TB = 374400;  // 0.26 inches (equal top and bottom)

// Spacing (twips: 1pt = 20 twips)
const SEC_BEFORE     = 190;   // ~9.5pt before section headers
const AFTER_RULE     = 60;    // ~3pt after horizontal rules
const AFTER_BULLET   = 28;    // ~1.4pt between bullets
const AFTER_JOB      = 180;   // ~9pt after job blocks
const AFTER_PROJ_TTL = 40;    // ~2pt after project titles

// Typography
const FONT    = "Calibri";
const SZ_NAME    = 28;   // 14pt
const SZ_CONTACT = 18;   // 9pt
const SZ_SECTION = 22;   // 11pt
const SZ_BODY    = 20;   // 10pt
```

### Spacing fill algorithm

After content generation, if bottom margin > top margin + 3pt:
1. Increment SEC_BEFORE and AFTER_JOB by 10 twips each
2. Regenerate DOCX and PDF
3. Re-check margin symmetry
4. Repeat until `abs(top - bottom) < 2pt`

Never leave a large blank gap at the bottom of the page.

## Resume content rules (summary — full version in RESUME_RULES.md)

### Section order
Summary → Technical Skills → Experience → Projects → Education

### Technical skills format
- Bold category labels in named rows: "Programming & Query Languages:", "Cloud & MLOps:", etc.
- Max 5 rows. One concise line per row.
- Only include skills relevant to the target JD.
- Never dump all skills as a single paragraph.

### Bullet writing rules
- XYZ format: "Accomplished X as measured by Y by doing Z"
- Every bullet starts with strong action verb (built, designed, deployed, reduced, increased)
- Banned words: "various", "multiple", "several", "helped", "assisted", "utilized", "responsible for"
- Zero em-dashes (—) in any bullet
- Zero hyphens ( - ) as bullet markers
- Each bullet ≤ 220 characters of plain text
- No word repeats across 3+ bullets in the same section

### Summary rules
- 2-4 lines max
- Structure: credibility + unique strengths + measurable results
- Must include target job title from JD
- Readable and impressive in 7-10 seconds

## Cover letter rules

- Single page, 3-4 paragraphs
- Opening: specific company name + role title + genuine reason for interest (not generic)
- Body: 2 strongest achievements mapped directly to top JD requirements
- Close: enthusiasm + availability + call to action
- Ban: "I am writing to express my interest", "I believe I would be a great fit", "Dear Hiring Manager" (use actual name when available)
- Must reference specific JD terms by name

## Streamlit UI design (`app.py`)

### Layout
- Left panel: JD text area + base resume file uploader
- Right panel: results (ATS scores, download buttons, gate status)
- "Forge Resume" button triggers full pipeline
- Progress bar with step labels (Parsing → Scoring → Tailoring → Validating → Generating)

### Sidebar
- Base resume selector dropdown (DA / DS / AI-ML)
- ATS target score slider (default 90, range 75-100)
- Detailed gap analysis toggle

### State management
- Use `st.session_state` to cache: parsed JD, parsed resume, ATS scores, generated PDFs
- Never re-call Claude API on Streamlit rerun unless inputs changed
- Store run history in session for before/after comparison

## Testing

### Required unit tests
- `test_ats_scorer.py`: each scoring component with known JD/resume pairs, edge cases (empty JD, resume with zero matching skills)
- `test_quality_gates.py`: each gate with passing and failing inputs
- `test_jd_parser.py`: extraction against 5+ real JD formats (LinkedIn, Greenhouse, Lever, plain text)

### Required integration test
- `test_pipeline.py`: full run with sample JD + base resume → assert PDF exists, passes all hard gates, ATS score ≥ 85%

## Dependencies

```toml
[project]
name = "resumeforge"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "anthropic>=0.42.0",
    "typer>=0.15.0",
    "streamlit>=1.40.0",
    "pdfplumber>=0.11.0",
    "python-docx>=1.1.0",
    "spacy>=3.8.0",
    "rapidfuzz>=3.10.0",
    "pydantic>=2.9.0",
    "python-dotenv>=1.0.0",
    "rich>=13.9.0",
]

[project.scripts]
resumeforge = "resumeforge.cli:app"
```

System requirements: `libreoffice` (DOCX→PDF), `node` + `docx` npm package (resume DOCX build).

## Things that will bite you

- LibreOffice headless conversion sometimes adds a second page when spacing is generous. Always verify `len(pdf.pages) == 1` after conversion.
- pdfplumber positions are in PDF points (72 per inch), not pixels. All margin math uses points.
- Node.js `docx` library and Python `python-docx` are different tools. Use Node `docx` for resume generation (fine spacing control). Use `python-docx` for cover letters only.
- Claude API returns em-dashes in bullets even when told not to. Quality gates catch this; the retry loop fixes it. Never skip quality gates.
- spaCy NER misses many tech skills ("LangGraph", "Qdrant", "FastMCP"). The `skills_db` dictionary is the primary matcher; spaCy supplements for novel terms.
- Streamlit reruns the full script on every widget interaction. Cache expensive operations (Claude API calls, PDF generation) in `st.session_state`.
- `rapidfuzz` is for fuzzy skill synonym matching ("ML" ↔ "Machine Learning"). Use threshold ≥ 90 to prevent false positives. Exact match always takes priority.
- If RESUME_RULES.md and CLAUDE.md conflict on any resume format rule, RESUME_RULES.md wins. It is the single source of truth for output formatting.
- The cover letter Claude API call is separate from the resume call. Do not try to generate both in one prompt — context pollution degrades quality.
- When the ATS scorer reports 100%, be suspicious. A perfect score usually means keyword stuffing. Target 90-95% for the sweet spot between optimization and readability.
