"""
Claude API — Resume Tailoring.

Assembles the full system prompt (RESUME_RULES + role + gap + resume + JD + schema),
calls claude-sonnet-4-6, parses and validates the TailoredResume JSON.

Retry logic:
  - JSON parse failure: up to 3 retries
  - ATS < 90 after re-score: up to 3 targeted retries
  - 429 rate limit: exponential backoff 2s → 4s → 8s
  - 5xx: retry up to 3x
"""

from __future__ import annotations

import json
import time

import anthropic
from pydantic import ValidationError

from .models import ATSResult, JDData, ResumeData, TailoredResume
from .utils import log, read_resume_rules, token_usage

MODEL = "claude-sonnet-4-6"
TEMPERATURE = 0.3
MAX_TOKENS = 8192  # increased from 4096 to prevent JSON truncation with 3-4 experience entries


def _build_system_prompt(
    rules_text: str,
    gap_analysis_text: str,
) -> str:
    return f"""{rules_text}

---

## YOUR ROLE

You are an expert ATS-optimized resume writer. Your sole job is to tailor the provided base resume to the target job description while strictly following ALL rules above.

You will receive:
1. The candidate's base resume (JSON)
2. The target job description (JSON)
3. A gap analysis listing missing skills with their JD frequency

Your output MUST be a single valid JSON object matching the TailoredResume schema — nothing else.

---

## GAP ANALYSIS — MISSING SKILLS TO INCORPORATE

{gap_analysis_text}

Incorporate these missing skills naturally into existing bullets or the skills section.
Do NOT add new bullets — only weave keywords into existing bullet text where truthful and natural.
Do NOT invent metrics or achievements — only use real numbers from the base resume.
"""


def _build_user_message(
    resume: ResumeData,
    jd: JDData,
    schema_json: str,
) -> str:
    exp_count = len(resume.experience)
    return f"""## BASE RESUME (JSON)
{resume.model_dump_json(indent=2)}

## TARGET JOB DESCRIPTION (JSON)
{jd.model_dump_json(indent=2)}

## CRITICAL CONSTRAINTS (read before writing a single word)

1. EXPERIENCE COUNT: The base resume has {exp_count} job entr{'y' if exp_count == 1 else 'ies'}.
   Your output MUST contain exactly {exp_count} experience entries in the same order.
   NEVER drop, merge, or omit any job. If space is tight, reduce bullets per job — NOT the jobs themselves.

2. EXACT JD PHRASES — copy verbatim, do not paraphrase:
   - Casing: "Power BI" not "power bi"; "SQL" not "sql"
   - Slashes: "ETL/ELT" not "ETL or ELT"; "KYC/AML" not "KYC and AML"
   - Hyphens: use "data-driven" if the JD hyphenates it
   - Connectors: match "or" vs "and" exactly as written in the JD
   - Parentheticals: copy exactly if the JD includes them (e.g. "Excel (Pivot Tables)")

3. FREQUENCY — top 5-6 JD phrases must appear in AT LEAST 2 of:
   (a) summary  (b) a skills row label or item  (c) a bullet
   Single-occurrence phrases only need 1 location.

4. SKILLS ROW LABELS must mirror JD terminology:
   JD says "BI tools" → label "BI Tools & Data Visualization"
   JD says "ETL/ELT tools" → label "ETL/ELT & Data Engineering"
   Do NOT include ** in any JSON key — output plain text keys only.

## OUTPUT SCHEMA
Your response must be valid JSON matching this schema exactly:
{schema_json}

Output only the JSON object. No markdown fences, no explanation.
"""


def _format_gap_analysis(gap_analysis, missing_skills: list[str]) -> str:
    if not missing_skills:
        return "No critical gaps — all required skills are present."

    lines = ["Skills missing from resume that appear in the JD:"]
    for item in gap_analysis:
        if item.skill in missing_skills:
            lines.append(f"  - {item.skill} (appears {item.jd_frequency}x in JD, section: {item.section})")
    return "\n".join(lines)


def _format_gate_failures(hard_failures: list[str]) -> str:
    if not hard_failures:
        return ""
    lines = ["The previous output FAILED these quality checks. Fix all of them:"]
    for f in hard_failures:
        lines.append(f"  - {f}")
    return "\n".join(lines)


def _parse_response(content: str) -> TailoredResume:
    """Extract and parse JSON from Claude's response."""
    # Strip any accidental markdown fences
    content = content.strip()
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    data = json.loads(content)
    return TailoredResume.model_validate(data)


def tailor_resume(
    resume: ResumeData,
    jd: JDData,
    pre_score: ATSResult,
    client: anthropic.Anthropic | None = None,
) -> TailoredResume:
    """
    Call Claude to tailor the resume. Returns a validated TailoredResume.

    The caller (pipeline.py) handles re-score retries and gate retries.
    This function handles low-level API errors (429, 5xx, JSON parse failures).
    """
    if client is None:
        client = anthropic.Anthropic()

    rules_text = read_resume_rules()
    schema_json = json.dumps(TailoredResume.model_json_schema(), indent=2)
    gap_text = _format_gap_analysis(pre_score.gap_analysis, pre_score.missing_hard_skills)

    system_prompt = _build_system_prompt(rules_text, gap_text)
    user_message = _build_user_message(resume, jd, schema_json)

    max_attempts = 3
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )

            token_usage.record(
                f"tailor (attempt {attempt})",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            raw = response.content[0].text
            tailored = _parse_response(raw)

            # Ensure location is set to job location (not candidate's location)
            if jd.location:
                tailored.contact.location = jd.location

            log.info(f"Resume tailored successfully (attempt {attempt})")
            return tailored

        except anthropic.RateLimitError as exc:
            wait = 2.0 ** (attempt - 1)
            log.warning(f"Rate limit hit (attempt {attempt}). Waiting {wait}s...")
            time.sleep(wait)
            last_exc = exc

        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                wait = 2.0 ** (attempt - 1)
                log.warning(f"Server error {exc.status_code} (attempt {attempt}). Waiting {wait}s...")
                time.sleep(wait)
                last_exc = exc
            else:
                raise

        except (json.JSONDecodeError, ValidationError) as exc:
            log.warning(f"JSON parse/validation error (attempt {attempt}): {exc}")
            last_exc = exc
            if attempt < max_attempts:
                # Add retry instruction
                user_message += "\n\nYour previous response was not valid JSON. Output ONLY the JSON object."

    raise RuntimeError(f"tailor_resume failed after {max_attempts} attempts: {last_exc}") from last_exc


def tailor_with_gap_feedback(
    resume: ResumeData,
    jd: JDData,
    previous_tailored: TailoredResume,
    post_score: ATSResult,
    client: anthropic.Anthropic | None = None,
) -> TailoredResume:
    """
    Targeted retry when ATS re-score < 90%.
    Sends previous output + specific gap + fix instruction.
    """
    if client is None:
        client = anthropic.Anthropic()

    rules_text = read_resume_rules()
    schema_json = json.dumps(TailoredResume.model_json_schema(), indent=2)
    gap_text = _format_gap_analysis(post_score.gap_analysis, post_score.missing_hard_skills)

    system_prompt = _build_system_prompt(rules_text, gap_text)

    user_message = f"""## PREVIOUS TAILORED RESUME (needs improvement)
{previous_tailored.model_dump_json(indent=2)}

## TARGET JOB DESCRIPTION (JSON)
{jd.model_dump_json(indent=2)}

## INSTRUCTION
The resume above scored {post_score.total_score:.1f}/100 ATS — below the 94% threshold.
The gap analysis above lists which required skills are still missing.

Incorporate the missing keywords naturally into EXISTING bullet text or skills rows only.
Do NOT add new bullets, do NOT change structure, do NOT exceed 220 characters per bullet.
Do NOT invent metrics. Only weave the missing skill names into sentences where truthful.

EXACT PHRASE RULE: Use the EXACT term from the JD — copy the casing, slashes, and connector
words verbatim. "Power BI" not "power bi". "ETL/ELT" not "ETL". Never use a synonym when
the exact JD phrase is available.

## OUTPUT SCHEMA
{schema_json}

Output only the JSON object. No markdown, no explanation.
"""

    max_attempts = 2
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )

            token_usage.record(
                f"tailor_gap_retry (attempt {attempt})",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            raw = response.content[0].text
            tailored = _parse_response(raw)

            if jd.location:
                tailored.contact.location = jd.location

            return tailored

        except anthropic.RateLimitError as exc:
            wait = 2.0 ** attempt
            log.warning(f"Rate limit hit in gap retry. Waiting {wait}s...")
            time.sleep(wait)
            last_exc = exc

        except (json.JSONDecodeError, ValidationError) as exc:
            log.warning(f"Gap retry parse error (attempt {attempt}): {exc}")
            last_exc = exc

    log.warning(f"Gap retry failed after {max_attempts} attempts. Using previous output.")
    return previous_tailored


def tailor_with_gate_feedback(
    resume: ResumeData,
    jd: JDData,
    previous_tailored: TailoredResume,
    hard_failures: list[str],
    client: anthropic.Anthropic | None = None,
) -> TailoredResume:
    """
    Targeted retry when quality gates fail.
    Sends previous output + exact failure reasons.
    """
    if client is None:
        client = anthropic.Anthropic()

    rules_text = read_resume_rules()
    schema_json = json.dumps(TailoredResume.model_json_schema(), indent=2)
    failure_text = _format_gate_failures(hard_failures)

    system_prompt = _build_system_prompt(rules_text, "")

    user_message = f"""## PREVIOUS TAILORED RESUME (has formatting violations)
{previous_tailored.model_dump_json(indent=2)}

## TARGET JOB DESCRIPTION (JSON)
{jd.model_dump_json(indent=2)}

## QUALITY GATE FAILURES — FIX ALL OF THESE
{failure_text}

Fix ONLY the listed violations. Do not change anything else.
Do not add new bullets. Keep all content identical except the violations.

## OUTPUT SCHEMA
{schema_json}

Output only the JSON object. No markdown, no explanation.
"""

    max_attempts = 2
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )

            token_usage.record(
                f"tailor_gate_retry (attempt {attempt})",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            raw = response.content[0].text
            tailored = _parse_response(raw)

            if jd.location:
                tailored.contact.location = jd.location

            return tailored

        except anthropic.RateLimitError as exc:
            wait = 2.0 ** attempt
            log.warning(f"Rate limit in gate retry. Waiting {wait}s...")
            time.sleep(wait)
            last_exc = exc

        except (json.JSONDecodeError, ValidationError) as exc:
            log.warning(f"Gate retry parse error (attempt {attempt}): {exc}")
            last_exc = exc

    log.warning("Gate retry failed. Proceeding with violations flagged.")
    return previous_tailored
