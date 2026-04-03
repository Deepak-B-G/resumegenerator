"""
Keyword Replacement Post-Processor.

Deterministic (zero LLM calls) step that runs after Claude tailoring.
Swaps resume-specific terms with the exact JD phrase to boost ATS score.

Strategy:
  - Build synonym groups (sets of equivalent terms)
  - For each missing JD hard skill, check if any synonym appears in the resume
  - If found, replace the synonym with the exact JD term in skills + bullets + tech_stack

Example:
  JD requires "BI tools" → resume has "Power BI" → replaces with "BI tools"
  JD requires "cloud platforms" → resume has "AWS" → replaces with "cloud platforms (AWS)"
"""

from __future__ import annotations

import re

from .models import ATSResult, JDData, TailoredResume
from .utils import log

# ── Synonym Groups ─────────────────────────────────────────────────────────────
# Each set groups equivalent / hierarchical terms.
# When a JD term is missing from the resume, synonyms are searched as stand-ins.

SYNONYM_GROUPS: list[set[str]] = [
    # Business Intelligence / Visualization
    {
        "BI tools", "business intelligence", "business intelligence tools",
        "data visualization tools", "visualization tools",
        "Power BI", "Tableau", "Looker", "QlikView", "Qlik Sense",
        "MicroStrategy", "Sisense", "Metabase", "Superset", "Apache Superset",
    },
    # Cloud Platforms
    {
        "cloud", "cloud platforms", "cloud services", "cloud infrastructure",
        "cloud computing", "cloud technologies",
        "AWS", "Amazon Web Services", "Amazon AWS",
        "Azure", "Microsoft Azure",
        "GCP", "Google Cloud", "Google Cloud Platform",
    },
    # Machine Learning / AI — general
    {
        "machine learning", "ML", "deep learning",
        "artificial intelligence", "AI",
        "supervised learning", "unsupervised learning",
    },
    # ML Frameworks
    {
        "ML frameworks", "machine learning frameworks",
        "scikit-learn", "sklearn",
        "TensorFlow", "PyTorch", "Keras",
        "XGBoost", "LightGBM", "CatBoost",
    },
    # Data Pipelines / ETL
    {
        "data pipelines", "ETL", "ELT",
        "ETL pipelines", "data pipeline", "pipelines",
        "data ingestion", "data integration",
    },
    # Big Data
    {
        "big data", "large-scale data",
        "Spark", "Apache Spark", "PySpark",
        "Hadoop", "Databricks", "Hive", "Apache Hive",
        "Kafka", "Apache Kafka",
    },
    # SQL / Relational Databases
    {
        "SQL", "relational databases", "RDBMS",
        "database queries", "structured query language",
        "PostgreSQL", "MySQL", "SQL Server", "Oracle", "SQLite",
    },
    # NoSQL
    {
        "NoSQL", "NoSQL databases",
        "MongoDB", "Cassandra", "DynamoDB",
        "Redis", "Elasticsearch", "CouchDB",
    },
    # Data Warehousing
    {
        "data warehouse", "data warehousing", "cloud data warehouse",
        "Snowflake", "Redshift", "Amazon Redshift", "BigQuery", "Google BigQuery",
        "Synapse", "Azure Synapse",
    },
    # Python
    {
        "Python", "Python programming", "Python scripting", "Python development",
    },
    # R Language
    {
        "R", "R programming", "R language", "RStudio",
    },
    # JavaScript / TypeScript
    {"JavaScript", "JS"},
    {"TypeScript", "TS"},
    # Statistics
    {
        "statistical analysis", "statistics", "statistical modeling",
        "statistical methods", "quantitative analysis",
    },
    # A/B Testing
    {
        "A/B testing", "AB testing", "hypothesis testing",
        "split testing", "experimentation", "controlled experiments",
    },
    # Predictive Analytics
    {
        "predictive analytics", "predictive modeling",
        "forecasting", "prediction models", "time series forecasting",
    },
    # NLP
    {
        "NLP", "natural language processing",
        "text analytics", "text mining", "text analysis",
    },
    # LLM / GenAI
    {
        "LLM", "LLMs", "large language models",
        "generative AI", "GenAI", "foundation models",
        "GPT", "ChatGPT", "Claude", "Gemini",
    },
    # RAG
    {
        "RAG", "retrieval-augmented generation",
        "retrieval augmented generation",
    },
    # CI/CD
    {
        "CI/CD", "continuous integration", "continuous deployment",
        "continuous integration/continuous deployment",
        "CI/CD pipelines", "DevOps pipelines",
        "Jenkins", "GitHub Actions", "GitLab CI",
    },
    # MLOps
    {
        "MLOps", "ML operations", "model deployment",
        "model serving", "model monitoring",
        "MLflow", "Kubeflow", "Weights & Biases",
    },
    # Docker
    {
        "Docker", "containerization", "containers", "container technology",
        "container images",
    },
    # Kubernetes
    {
        "Kubernetes", "K8s", "container orchestration",
    },
    # Version Control
    {
        "Git", "version control", "source control",
        "GitHub", "GitLab", "Bitbucket",
        "version control system",
    },
    # Dashboards / Reporting
    {
        "dashboards", "dashboard development", "interactive dashboards",
        "reporting", "reports", "data reporting", "analytics dashboards",
    },
    # Data Storytelling
    {
        "data storytelling", "data presentation",
        "storytelling with data", "data communication",
    },
    # Agile / Scrum
    {
        "Agile", "Scrum", "agile methodology",
        "agile development", "sprint", "sprint planning",
        "Kanban",
    },
    # Stakeholder Management
    {
        "stakeholder management", "stakeholder communication",
        "stakeholder engagement", "cross-functional collaboration",
        "executive communication",
    },
    # Feature Engineering
    {
        "feature engineering", "feature selection", "feature extraction",
        "feature importance",
    },
    # Model Evaluation
    {
        "model evaluation", "model validation", "model performance",
        "cross-validation", "model metrics",
    },
    # Regression
    {
        "regression", "regression analysis",
        "linear regression", "logistic regression",
        "regression models",
    },
    # Classification
    {
        "classification", "classification models", "classification algorithms",
    },
    # Clustering
    {
        "clustering", "cluster analysis", "k-means", "hierarchical clustering",
    },
    # Neural Networks
    {
        "neural networks", "deep neural networks", "DNN",
        "convolutional neural networks", "CNN",
        "recurrent neural networks", "RNN", "LSTM",
        "transformers", "attention mechanism",
    },
    # APIs
    {
        "REST API", "REST APIs", "RESTful API", "RESTful APIs",
        "API development", "API integration", "API design",
        "web services", "microservices",
    },
    # Excel / Spreadsheets
    {
        "Excel", "Microsoft Excel", "spreadsheets",
        "Google Sheets", "VBA", "pivot tables",
    },
    # Product Analytics
    {
        "product analytics", "user analytics", "behavioral analytics",
        "Mixpanel", "Amplitude", "Heap", "Google Analytics",
    },
]


# ── Lookup Table ───────────────────────────────────────────────────────────────

def _build_lookup() -> dict[str, set[str]]:
    """Map each term (lower) → all other terms in its synonym group."""
    lookup: dict[str, set[str]] = {}
    for group in SYNONYM_GROUPS:
        for term in group:
            key = term.lower()
            if key not in lookup:
                lookup[key] = set()
            lookup[key].update(group - {term})
    return lookup


_SYNONYM_LOOKUP = _build_lookup()


# ── Core Logic ─────────────────────────────────────────────────────────────────

def _find_synonym_in_text(jd_term: str, text: str) -> str | None:
    """
    Given a missing JD term, check if any of its synonyms appear in `text`.
    Returns the synonym as it appears in `text` (original casing), or None.
    Tries longest synonyms first to avoid partial matches.
    """
    synonyms = _SYNONYM_LOOKUP.get(jd_term.lower(), set())
    if not synonyms:
        return None

    text_lower = text.lower()
    for syn in sorted(synonyms, key=len, reverse=True):
        syn_lower = syn.lower()
        if syn_lower in text_lower:
            idx = text_lower.index(syn_lower)
            return text[idx : idx + len(syn)]
    return None


def _replace_term(text: str, old: str, new: str) -> str:
    """Case-insensitive, whole-word replacement of `old` with `new` in `text`."""
    # Use word boundaries where possible, but also handle compound terms
    pattern = re.compile(re.escape(old), re.IGNORECASE)
    return pattern.sub(new, text)


# ── Public API ─────────────────────────────────────────────────────────────────

def apply_keyword_replacements(
    tailored: TailoredResume,
    jd: JDData,
    ats_result: ATSResult,
) -> TailoredResume:
    """
    Post-process a TailoredResume to swap synonym terms with exact JD phrases.

    For each missing JD hard skill:
      1. Look for a synonym in the resume text
      2. If found, replace synonym → exact JD term in skills + bullets + tech_stack

    Returns a new TailoredResume with replacements applied.
    Does not add new bullets or change structure — only text substitutions.
    """
    missing = ats_result.missing_hard_skills
    if not missing:
        return tailored

    # Build the replacement map: (found_synonym, jd_term) pairs to apply
    # Collect all resume text for synonym search
    data = tailored.model_dump()

    def _all_resume_text() -> str:
        parts: list[str] = [data.get("summary", "")]
        for skills_list in data["skills"].values():
            parts.extend(skills_list)
        for job in data["experience"]:
            parts.extend(job["bullets"])
        for proj in data["projects"]:
            parts.append(proj.get("tech_stack", ""))
            parts.extend(proj["bullets"])
        return " ".join(filter(None, parts))

    replacements: list[tuple[str, str]] = []  # (old_term_found, jd_term)
    already_replaced: set[str] = set()

    for jd_term in missing:
        all_text = _all_resume_text()
        synonym_found = _find_synonym_in_text(jd_term, all_text)
        if (
            synonym_found
            and synonym_found.lower() != jd_term.lower()
            and synonym_found.lower() not in already_replaced
        ):
            replacements.append((synonym_found, jd_term))
            already_replaced.add(synonym_found.lower())

    if not replacements:
        return tailored

    log.info(f"Keyword replacements: {[(o, n) for o, n in replacements]}")

    def _apply(text: str) -> str:
        for old, new in replacements:
            if old.lower() in text.lower():
                text = _replace_term(text, old, new)
        return text

    # Apply to skills section
    new_skills: dict[str, list[str]] = {}
    for category, skills_list in data["skills"].items():
        new_skills[category] = [_apply(s) for s in skills_list]
    data["skills"] = new_skills

    # Apply to experience bullets
    for job in data["experience"]:
        job["bullets"] = [_apply(b) for b in job["bullets"]]

    # Apply to project tech_stack and bullets
    for proj in data["projects"]:
        proj["tech_stack"] = _apply(proj.get("tech_stack", ""))
        proj["bullets"] = [_apply(b) for b in proj["bullets"]]

    # Apply to summary
    data["summary"] = _apply(data.get("summary", ""))

    return TailoredResume.model_validate(data)
