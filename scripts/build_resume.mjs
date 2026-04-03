/**
 * build_resume.mjs — Node.js DOCX builder for ResumeForge.
 *
 * Reads tailored resume JSON from stdin (or a file path arg),
 * builds a precisely-spaced DOCX using the 'docx' npm package,
 * writes resume.docx to the output directory.
 *
 * Usage:
 *   node scripts/build_resume.mjs <json_file> <output_docx>
 *
 * Spacing constants are tunable via env vars for the fill algorithm.
 */

import { readFileSync, writeFileSync } from "fs";
import {
  Document,
  Paragraph,
  TextRun,
  HeadingLevel,
  AlignmentType,
  BorderStyle,
  WidthType,
  convertInchesToTwip,
  Packer,
  TabStopPosition,
  TabStopType,
  ShadingType,
} from "docx";

// ── Spacing Constants (tunable via env for fill algorithm) ────────────────────
const MARGIN_LR = parseInt(process.env.RF_MARGIN_LR ?? "365760");   // 0.40 in EMU
const MARGIN_TB = parseInt(process.env.RF_MARGIN_TB ?? "374400");   // 0.26 in EMU

// Twips: 1pt = 20 twips
const SEC_BEFORE     = parseInt(process.env.RF_SEC_BEFORE     ?? "190");  // ~9.5pt before section header
const AFTER_RULE     = parseInt(process.env.RF_AFTER_RULE     ?? "60");   // ~3pt after horizontal rule
const AFTER_BULLET   = parseInt(process.env.RF_AFTER_BULLET   ?? "28");   // ~1.4pt between bullets
const AFTER_JOB      = parseInt(process.env.RF_AFTER_JOB      ?? "180");  // ~9pt after job block
const AFTER_PROJ_TTL = parseInt(process.env.RF_AFTER_PROJ_TTL ?? "40");   // ~2pt after project title
const AFTER_SUMMARY  = parseInt(process.env.RF_AFTER_SUMMARY  ?? "120");  // spacing after summary

// Typography
const FONT        = "Calibri";
const SZ_NAME     = 33;   // 16.5pt
const SZ_CONTACT  = 16;   // 8pt
const SZ_SECTION  = 19;   // 9.5pt
const SZ_BODY     = 16;   // 8pt

// Colors
const COLOR_BLACK  = "000000";
const COLOR_GRAY   = "555555";

// ── Helpers ───────────────────────────────────────────────────────────────────

/**
 * Parse markdown bold (**text**) into TextRun array.
 * Returns an array of TextRun objects with bold applied where needed.
 */
function parseBold(text, baseSize = SZ_BODY) {
  const runs = [];
  const parts = text.split(/(\*\*[^*]+\*\*)/);
  for (const part of parts) {
    if (part.startsWith("**") && part.endsWith("**")) {
      runs.push(new TextRun({
        text: part.slice(2, -2),
        bold: true,
        font: FONT,
        size: baseSize,
      }));
    } else if (part) {
      runs.push(new TextRun({
        text: part,
        font: FONT,
        size: baseSize,
      }));
    }
  }
  return runs;
}

function bodyParagraph(text, spacingAfter = AFTER_BULLET, indent = 0) {
  return new Paragraph({
    children: parseBold(text),
    spacing: { after: spacingAfter, line: 276, lineRule: "auto" },
    indent: indent ? { left: indent } : undefined,
  });
}

function bulletParagraph(text, spacingAfter = AFTER_BULLET) {
  // Strip leading bullet chars from JSON (may already have •)
  const clean = text.replace(/^[•·\-–—*]\s*/, "");
  return new Paragraph({
    children: [
      new TextRun({ text: "• ", font: FONT, size: SZ_BODY }),
      ...parseBold(clean),
    ],
    spacing: { after: spacingAfter, line: 276, lineRule: "auto" },
    indent: { left: 120, hanging: 120 },
  });
}

function sectionHeader(title) {
  return [
    new Paragraph({
      children: [
        new TextRun({
          text: title.toUpperCase(),
          bold: true,
          font: FONT,
          size: SZ_SECTION,
          color: COLOR_BLACK,
        }),
      ],
      spacing: { before: SEC_BEFORE, after: AFTER_RULE },
      border: {
        bottom: {
          color: COLOR_BLACK,
          space: 1,
          style: BorderStyle.SINGLE,
          size: 6,
        },
      },
    }),
  ];
}

function jobHeaderParagraph(title, company, location, dateRange) {
  // Title | Company · Location ··········· DateRange
  const rightText = dateRange || "";
  return new Paragraph({
    children: [
      new TextRun({ text: title, bold: true, font: FONT, size: SZ_BODY }),
      new TextRun({ text: " | ", font: FONT, size: SZ_BODY, color: COLOR_GRAY }),
      new TextRun({ text: company, font: FONT, size: SZ_BODY }),
      location ? new TextRun({ text: ` · ${location}`, font: FONT, size: SZ_BODY, color: COLOR_GRAY }) : new TextRun({ text: "" }),
    ],
    spacing: { after: 20, line: 276, lineRule: "auto" },
    tabStops: [
      { type: TabStopType.RIGHT, position: TabStopPosition.MAX },
    ],
  });
}

function dateParagraph(dateRange) {
  return new Paragraph({
    children: [
      new TextRun({ text: dateRange, font: FONT, size: SZ_BODY, color: COLOR_GRAY, italics: true }),
    ],
    spacing: { after: 30 },
    alignment: AlignmentType.RIGHT,
  });
}

// ── Section Builders ──────────────────────────────────────────────────────────

function buildContact(contact) {
  const namePara = new Paragraph({
    children: [
      new TextRun({ text: contact.name || "", bold: true, font: FONT, size: SZ_NAME }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 30 },
  });

  const contactParts = [
    contact.location,
    contact.phone,
    contact.email,
    contact.linkedin ? contact.linkedin.replace("https://", "") : null,
    contact.github ? contact.github.replace("https://", "") : null,
    contact.portfolio,
  ].filter(Boolean);

  const contactPara = new Paragraph({
    children: [
      new TextRun({
        text: contactParts.join("  |  "),
        font: FONT,
        size: SZ_CONTACT,
        color: COLOR_GRAY,
      }),
    ],
    alignment: AlignmentType.CENTER,
    spacing: { after: 60 },
  });

  return [namePara, contactPara];
}

function buildSummary(summary) {
  if (!summary) return [];
  return [
    ...sectionHeader("Summary"),
    new Paragraph({
      children: parseBold(summary),
      spacing: { after: AFTER_SUMMARY, line: 276, lineRule: "auto" },
    }),
  ];
}

function buildSkills(skills) {
  if (!skills || Object.keys(skills).length === 0) return [];
  const paras = [...sectionHeader("Technical Skills")];
  for (const [category, skillList] of Object.entries(skills)) {
    if (!skillList || skillList.length === 0) continue;
    // Strip any ** markdown artifacts the LLM may have included in the key
    const cleanCategory = category.replace(/\*\*/g, "").replace(/:$/, "").trim();
    paras.push(new Paragraph({
      children: [
        new TextRun({ text: `${cleanCategory}: `, bold: true, font: FONT, size: SZ_BODY }),
        new TextRun({ text: skillList.join(", "), font: FONT, size: SZ_BODY }),
      ],
      spacing: { after: 30, line: 276, lineRule: "auto" },
    }));
  }
  return paras;
}

function buildExperience(experience) {
  if (!experience || experience.length === 0) return [];
  const paras = [...sectionHeader("Professional Experience")];

  for (let i = 0; i < experience.length; i++) {
    const job = experience[i];
    const dateRange = [job.start_date, job.end_date].filter(Boolean).join(" – ");
    const isLast = i === experience.length - 1;

    // Title + Company line
    paras.push(new Paragraph({
      children: [
        new TextRun({ text: job.title || "", bold: true, font: FONT, size: SZ_BODY }),
        new TextRun({ text: "  |  ", font: FONT, size: SZ_BODY, color: COLOR_GRAY }),
        new TextRun({ text: job.company || "", font: FONT, size: SZ_BODY }),
        job.location
          ? new TextRun({ text: `  ·  ${job.location}`, font: FONT, size: SZ_BODY, color: COLOR_GRAY })
          : new TextRun({ text: "" }),
        new TextRun({ text: "  " }),
        new TextRun({ text: dateRange, font: FONT, size: SZ_BODY, color: COLOR_GRAY, italics: true }),
      ],
      spacing: { after: 30, line: 276, lineRule: "auto" },
      tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }],
    }));

    // Bullets
    const bullets = job.bullets || [];
    for (let j = 0; j < bullets.length; j++) {
      const isLastBullet = j === bullets.length - 1;
      paras.push(bulletParagraph(
        bullets[j],
        isLastBullet && !isLast ? AFTER_JOB : AFTER_BULLET
      ));
    }
  }
  return paras;
}

function buildProjects(projects) {
  if (!projects || projects.length === 0) return [];
  const paras = [...sectionHeader("Projects")];

  for (let i = 0; i < projects.length; i++) {
    const proj = projects[i];
    const isLast = i === projects.length - 1;

    // Title + tech stack
    paras.push(new Paragraph({
      children: [
        new TextRun({ text: proj.title || "", bold: true, font: FONT, size: SZ_BODY }),
        proj.tech_stack
          ? new TextRun({ text: `  |  ${proj.tech_stack}`, font: FONT, size: SZ_BODY, color: COLOR_GRAY })
          : new TextRun({ text: "" }),
      ],
      spacing: { after: AFTER_PROJ_TTL, line: 276, lineRule: "auto" },
    }));

    // Bullets
    const bullets = proj.bullets || [];
    for (let j = 0; j < bullets.length; j++) {
      const isLastBullet = j === bullets.length - 1;
      paras.push(bulletParagraph(
        bullets[j],
        isLastBullet && !isLast ? AFTER_JOB : AFTER_BULLET
      ));
    }
  }
  return paras;
}

function buildEducation(education) {
  if (!education || education.length === 0) return [];
  const paras = [...sectionHeader("Education")];

  for (const edu of education) {
    // Degree | Institution  GradYear
    paras.push(new Paragraph({
      children: [
        new TextRun({ text: edu.degree || "", bold: true, font: FONT, size: SZ_BODY }),
        edu.institution
          ? new TextRun({ text: `  |  ${edu.institution}`, font: FONT, size: SZ_BODY })
          : new TextRun({ text: "" }),
        edu.graduation_year
          ? new TextRun({ text: `  ·  ${edu.graduation_year}`, font: FONT, size: SZ_BODY, color: COLOR_GRAY, italics: true })
          : new TextRun({ text: "" }),
        edu.gpa
          ? new TextRun({ text: `  ·  GPA: ${edu.gpa}`, font: FONT, size: SZ_BODY, color: COLOR_GRAY })
          : new TextRun({ text: "" }),
      ],
      spacing: { after: 30, line: 276, lineRule: "auto" },
    }));

    if (edu.coursework && edu.coursework.length > 0) {
      paras.push(new Paragraph({
        children: [
          new TextRun({ text: "Relevant Coursework: ", bold: true, font: FONT, size: SZ_BODY }),
          new TextRun({ text: edu.coursework.join(", "), font: FONT, size: SZ_BODY }),
        ],
        spacing: { after: 30, line: 276, lineRule: "auto" },
      }));
    }
  }
  return paras;
}

// ── Main ──────────────────────────────────────────────────────────────────────

const [,, jsonFile, outputDocx] = process.argv;

if (!jsonFile || !outputDocx) {
  console.error("Usage: node scripts/build_resume.mjs <json_file> <output_docx>");
  process.exit(1);
}

const resumeData = JSON.parse(readFileSync(jsonFile, "utf-8"));

const allParagraphs = [
  ...buildContact(resumeData.contact || {}),
  ...buildSummary(resumeData.summary || ""),
  ...buildSkills(resumeData.skills || {}),
  ...buildExperience(resumeData.experience || []),
  ...buildProjects(resumeData.projects || []),
  ...buildEducation(resumeData.education || []),
];

const doc = new Document({
  sections: [{
    properties: {
      page: {
        margin: {
          top: MARGIN_TB,
          bottom: MARGIN_TB,
          left: MARGIN_LR,
          right: MARGIN_LR,
        },
      },
    },
    children: allParagraphs,
  }],
});

const buffer = await Packer.toBuffer(doc);
writeFileSync(outputDocx, buffer);
console.log(`DOCX written to ${outputDocx}`);
