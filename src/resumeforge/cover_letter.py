"""
Claude API — Cover Letter Generation.

Completely separate from resume tailoring to avoid context pollution.
Uses claude-sonnet-4-6, temp=0.3, max_tokens=2048.
"""

from __future__ import annotations

import time

import anthropic

from .models import JDData, TailoredResume
from .utils import log, token_usage

MODEL = "claude-sonnet-4-6"
TEMPERATURE = 0.3
MAX_TOKENS = 2048

_COVER_LETTER_RULES = """
You are a professional cover letter writer. Write a single-page cover letter following these rules:

STRUCTURE:
- Paragraph 1 (opening): State the exact role title and company name. Give a genuine, specific reason for interest in THIS company — do NOT write a generic opener. Reference something real about the company (product, mission, growth, or tech stack from the JD).
- Paragraph 2 (achievement 1): Your strongest achievement that maps directly to the top JD requirement. Use specific numbers.
- Paragraph 3 (achievement 2): Second strongest achievement mapped to another key JD requirement. Use specific numbers.
- Paragraph 4 (close): Enthusiasm + specific availability + clear call to action.

BANNED PHRASES (never use these):
- "I am writing to express my interest"
- "I am excited to apply"
- "I believe I would be a great fit"
- "Dear Hiring Manager" (use "Dear [Name]," if name unknown use "Dear Hiring Team,")
- "I am a results-driven"
- "I am passionate about"
- "Please find my resume attached"
- "I look forward to hearing from you" (overused — use a more specific close)

FORMAT:
- Plain text, no markdown
- Single page (3-4 paragraphs)
- Formal but direct tone
- Use the candidate's real name in the sign-off
- Do NOT include the candidate's address or date — only: greeting, body, sign-off

OUTPUT:
Return only the cover letter text. No preamble, no explanation.
"""


def generate_cover_letter(
    tailored: TailoredResume,
    jd: JDData,
    client: anthropic.Anthropic | None = None,
) -> str:
    """
    Generate a tailored cover letter. Returns plain text string.
    Separate API call from resume tailoring — no shared context.
    """
    if client is None:
        client = anthropic.Anthropic()

    # Build top 2 achievements from resume bullets (first bullets of first 2 jobs)
    achievements: list[str] = []
    for job in tailored.experience[:3]:
        if job.bullets:
            achievements.append(f"At {job.company} ({job.title}): {job.bullets[0]}")
        if len(achievements) >= 2:
            break

    achievements_text = "\n".join(achievements) if achievements else "See resume bullets."

    user_message = f"""## CANDIDATE INFO
Name: {tailored.contact.name}
Email: {tailored.contact.email}
Phone: {tailored.contact.phone}

## TARGET ROLE
Title: {jd.title}
Company: {jd.company}
Location: {jd.location}

## JOB DESCRIPTION SUMMARY
Required skills: {", ".join(jd.required_hard_skills[:10])}
Key responsibilities:
{chr(10).join(f"  - {r}" for r in jd.responsibilities[:5])}

## CANDIDATE'S TOP ACHIEVEMENTS (from tailored resume)
{achievements_text}

## INSTRUCTION
Write a cover letter for this candidate applying to the role above.
Follow ALL rules in the system prompt exactly.
Use real company name "{jd.company}" and role title "{jd.title}".
Do not mention companies or roles NOT in this prompt.
"""

    max_attempts = 3
    last_exc: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE,
                system=_COVER_LETTER_RULES,
                messages=[{"role": "user", "content": user_message}],
            )

            token_usage.record(
                f"cover_letter (attempt {attempt})",
                response.usage.input_tokens,
                response.usage.output_tokens,
            )

            text = response.content[0].text.strip()
            log.info("Cover letter generated successfully.")
            return text

        except anthropic.RateLimitError as exc:
            wait = 2.0 ** (attempt - 1)
            log.warning(f"Rate limit in cover letter. Waiting {wait}s...")
            time.sleep(wait)
            last_exc = exc

        except anthropic.APIStatusError as exc:
            if exc.status_code >= 500:
                wait = 2.0
                log.warning(f"Server error {exc.status_code} in cover letter. Waiting {wait}s...")
                time.sleep(wait)
                last_exc = exc
            else:
                raise

    raise RuntimeError(f"cover_letter failed after {max_attempts} attempts: {last_exc}") from last_exc
