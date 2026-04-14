# ResumeForge 🚀

**ResumeForge** is a self-hosted resume tailoring engine designed to optimize your resume for applicant tracking systems (ATS) and tailor it to specific job descriptions using AI. It takes a job description and a base resume, assesses them with a robust ATS scoring algorithm, generates a tailored resume and cover letter using the Anthropic Claude API, and produces a strictly formatted, single-page PDF.

Say goodbye to expensive monthly subscriptions like Jobscan, Huntr, or Jobright, while producing demonstrably higher-quality offline PDFs fully tailored to the position you're after.

## Features ✨

- **ATS Scoring Engine:** A pure Python, non-LLM algorithm simulating Jobscan. Scores base resumes on hard skills, soft skills, keyword frequency, job title matching, and layout format.
- **AI Tailoring:** Uses Anthropic's `claude-sonnet-4-6` to weave in missing keywords naturally, maintaining credibility without generic stuffing or hallmark AI prose.
- **Strict Quality Gates:** Automated verification process for the final output. Ensures strict one-page PDF outputs, no em-dashes (-), <220 character bullet lengths, margin symmetry, and acceptable readability checks using `pdfplumber`. 
- **Auto PDF Adjustments:** Converts Node.js/Python DOCX generation tools seamlessly into PDFs via LibreOffice headless execution, recursively tweaking margins if the document leaves extensive whitespace.
- **Dual Interfaces:** Comes with an intuitive **Streamlit** web app alongside a highly capable **Typer** command-line interface.

## Tech Stack 🛠

- **Language:** Python 3.11+
- **AI Integration:** `anthropic` (Claude API)
- **NLP & Parsing:** `spaCy`, `rapidfuzz`, `pdfplumber`
- **UI & CLI:** `streamlit`, `typer`, `rich`
- **Required System Dependencies:** `libreoffice` (for DOCX to PDF conversion), `node` & `docx` npm package.

## Quickstart & Installation 🔧

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd resumeforge
   ```

2. **Set up the environment:**
   Store your Anthropic API key in a `.env` file at the root of the directory:
   ```env
   ANTHROPIC_API_KEY="sk-ant-api03-..."
   ```

3. **Install Python and Node dependencies:**
   This project uses `uv` for lightning-fast python package management.
   ```bash
   uv sync
   npm install  # for the DOCX Node builder
   ```

## Usage 💻

### Command Line Interface

- **Main Pipeline** (Tailors, Quality Checks, and Generates PDF):
  ```bash
  uv run resumeforge tailor --jd "paste or filepath" --resume base_da.pdf
  ```
- **Score Only Mode**:
  ```bash
  uv run resumeforge score --jd "paste" --resume output.pdf
  ```

### Web Application User Interface

Launch the interactive Streamlit UI to drag-and-drop your base resumes and job descriptions:
```bash
uv run resumeforge serve
```

## Architecture Flow 🏗

1. **Parser Layer:** Extracts structured data strings from your base resume and job description.
2. **ATS Scorer:** Runs the gap analysis to understand matching hard/soft skills.
3. **Claude Generation:** Tailors bullets focusing on the missing aspects without hallucinations.
4. **Validation Gate:** Performs aggressive layout checks. (Loops back to Claude up to 2 times upon PDF margin or text failures).
5. **Renderer:** Assembles and builds finalized `.docx` variants + converts them to clean `.pdf` instances via `pdfplumber` verifications.


## Test Changes

## Test changes 2