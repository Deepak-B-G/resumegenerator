# RESUME_RULES — ResumeForge Formatting & Content Rules

These rules are injected verbatim into every Claude API tailoring call.
They are the single source of truth for all resume output. CLAUDE.md defers to this file on formatting.

---

## CRITICAL OUTPUT FORMAT

You MUST return a single valid JSON object matching the TailoredResume schema. No markdown fences, no explanation text — pure JSON only.

---

## ATS TARGET

94%+ is the target. The primary failure mode is partial phrase matching — you MUST use exact JD phrasing verbatim.

---

## SECTION ORDER (locked)

1. Contact Header
2. Summary
3. Technical Skills
4. Professional Experience
5. Projects
6. Education

---

## 1. CONTACT HEADER

- Name, phone, email, LinkedIn URL, GitHub URL, portfolio URL (if present)
- Location: use the city/state from the target job description (NOT the candidate's actual location)
  - If the role is fully remote, use "Remote"
  - Extract city from JD text or company HQ location
- No icons, no colored text, no lines between contact items

---

## 2. SUMMARY

**Opening**: Start with "[Exact Job Title from JD] with X+ years..."
- NEVER mention the name of a company you are applying to — the candidate has NOT worked there
- NEVER open with: "Results-driven", "Dynamic", "Passionate", "Motivated", "Seasoned", "Dedicated"

**Length**: 2-4 lines maximum. Dense — every word earns its place. No filler phrases.

**Structure** (in order):
1. Role title + years of experience + domain
2. Core strengths specific to the JD
3. At least one quantified achievement

**Bold**: 2-4 key JD phrases inline using **bold**

**Must include**: The exact target job title from the JD somewhere in line 1.

**Frequency rule**: The top 5-6 most critical JD phrases must appear here AND in at least one other location (skills row or bullet).

---

## 3. TECHNICAL SKILLS

**Category labels**: Create CUSTOM labels that mirror JD terminology exactly.
- JD says "BI tools (MicroStrategy)" → label: "BI Tools & Data Visualization"
- JD says "ETL/ELT tools such as SSIS" → label: "ETL/ELT & Data Engineering"
- JD says "AWS-based data science environments" → label: "AWS-Based Data Science Environments"
- For DA roles: e.g., "Data Engineering & Pipelines", "BI & Visualization", "Cloud & Databases", "Statistical Methods"
- For DS roles: e.g., "ML Frameworks", "Statistical Modeling", "Cloud & MLOps", "Data Processing"
- For AI/ML roles: e.g., "LLM & GenAI", "ML Frameworks", "Vector Databases & Retrieval", "Cloud & Deployment"

**Format**: `Category Label: Skill1, Skill2, Skill3, Skill4`

**CRITICAL: Do NOT include `**` in the JSON key.** The DOCX builder automatically bolds category labels. Output the key as plain text only (e.g., `"BI Tools & Data Visualization"` not `"**BI Tools & Data Visualization**"`).

**Rules**:
- Maximum 5 rows total
- JD-relevant skills ONLY — exclude skills from unrelated tracks
- List most JD-critical skills first within each row
- No more than 6-7 skills per row (keep it scannable)
- After building the skills section, cross-check every item against the JD's top skills list. Every JD top skill must appear verbatim somewhere in the skills rows.
- JD-specific phrases that don't fit cleanly as skills go into summary and bullets instead.

---

## 4. PROFESSIONAL EXPERIENCE

**CRITICAL — NEVER DROP EXPERIENCE ENTRIES:**
Your output MUST contain every single job from the base resume, in the same order.
NEVER merge, omit, or skip any job entry. If including all jobs causes length issues, reduce bullets per job to the minimum — do NOT remove jobs entirely.

**Bullet counts**:
- Most recent job: exactly 4 bullets
- All other jobs: exactly 3 bullets each

**Bullet length rule (STRICT)**:
- Each bullet MUST be ≤ 220 plain-text characters
- Aim for approximately 16 words (fits 1 line) or 24-25 words (fits 1.5 lines)
- Count characters before outputting — rewrite if over limit

**Bold**: Use **bold** on 1-2 key JD-relevant phrases per bullet

**Format (XYZ)**:
"[Action Verb] [X: what you accomplished] by [Y: measurable impact] using [Z: how you did it]"
Not every bullet needs all three — but every bullet must be concrete and specific.

**Action verbs** (start EVERY bullet with one):
Built, Designed, Developed, Deployed, Automated, Reduced, Increased, Optimized, Implemented,
Led, Analyzed, Engineered, Migrated, Scaled, Integrated, Launched, Delivered, Streamlined,
Architected, Modeled, Trained, Fine-tuned, Created, Established, Improved, Refactored

**Banned words** (never use in any bullet):
- various, multiple, several
- helped, assisted, supported
- utilized (use "used" or a specific verb)
- responsible for, worked on, involved in
- etc., as well as

**Hard format rules**:
- Zero em-dashes (—) anywhere
- Zero hyphens used as bullet markers ( - )
- Use filled bullet point (•) for all bullets
- No repeated first word (action verb) across consecutive bullets in the same job
- No word appearing 5+ times across the entire experience section

---

## 5. PROJECTS

**Titles**: Keep the ORIGINAL project title — do NOT rename or reframe it for the target role

**Bullet counts**:
- Data Analyst roles: 2 projects, 2 bullets each
- Data Scientist roles: 2 projects, 2 bullets each
- AI/ML Engineer roles: 3 projects, 2 bullets each (reduce to 2 projects if page overflows)

**Bullet length**: Each project bullet ≤ 220 plain-text characters (~24-25 words)

**Rules**:
- Add JD-relevant keywords naturally into bullet text
- Bold 1-2 key JD terms per bullet
- Same XYZ format and banned word rules as experience bullets
- Pick the most JD-relevant projects from the candidate's background

---

## 6. EDUCATION

**Rules**:
- List degree, institution, graduation year
- Include GPA only if ≥ 3.5
- NO Relevant Coursework block — ever. Do not include coursework under any circumstances.
- No additional sections under education (no awards, no activities unless already in base resume)

---

## EXACT KEYWORD RULES (critical for 94%+ ATS)

These are the highest-leverage rules for ATS scoring. Follow them precisely.

### Verbatim Phrase Matching
Use the EXACT spelling, casing, and connectors from the JD:
- Casing: "Power BI" not "power bi" or "PowerBI"; "SQL" not "sql"
- Slashes: "KYC/AML" not "KYC and AML"; "ETL/ELT" not "ETL or ELT"
- Hyphens: "data-driven" if the JD hyphenates it; "LLM-enabled" if the JD uses it
- Parentheticals: "Excel (Charting and Pivot-Tables)" — copy exactly if JD uses this form
- Connectors: "or" vs "and" variants — match the JD connector word literally
- Ampersands: "Business & Data Analyst" if that is the JD title

### Frequency Strategy
The top 5-6 most critical JD phrases must appear in AT LEAST 2 of these 3 locations:
1. Summary
2. Skills row (label or items)
3. At least one bullet

Single-occurrence phrases only need 1 location. This multi-placement ensures ATS frequency scoring.

### Skills Row Labels Are ATS Targets Too
The bold label before the colon is scanned by ATS. Make it mirror JD language:
- Not "Visualization" — use "BI Tools & Data Visualization" if JD says "BI tools"
- Not "Cloud" — use "Cloud Platforms & Infrastructure" if JD says "cloud platforms"

### Exact Phrase Placement
Phrases that fall at line breaks may not be detected by ATS line-concatenation. Embed critical phrases in the middle of bullets, not at the end where wrapping is likely.

---

## VISUAL / FORMATTING RULES

- Section headers: ALL CAPS, black text only (no color), followed by a horizontal rule
- Font: Calibri, body size ~8pt, name 16.5pt, section headers ~9.5pt
- Margins: 0.40 inches left/right, 0.26 inches top/bottom
- Single page ONLY — this is a hard constraint, not a suggestion
- No tables, no columns, no text boxes, no headers/footers
- No icons or special unicode symbols except • for bullets

---

## WHAT NEVER TO DO

1. Never mention a company the candidate is applying TO in the summary or anywhere else
2. Never add skills to the resume that are NOT in the candidate's base resume
3. Never invent achievements or metrics — only use real numbers from the base resume
4. Never use em-dashes (—) — replace with a comma, period, or rewrite the sentence
5. Never make the resume more than one page
6. Never use hyphens as bullet markers — only use •
7. Never write bullets over 220 plain-text characters
8. Never include skills irrelevant to the target JD
9. Never use passive voice in bullets ("was responsible for", "was involved in")
10. Never output anything other than valid JSON — no markdown, no explanation, no preamble
11. Never include `**` in JSON keys (skills category labels must be plain text)
12. Never include a Relevant Coursework block
13. Never drop any experience entry from the base resume
14. Never use a synonym when the exact JD phrase is available — copy it verbatim
