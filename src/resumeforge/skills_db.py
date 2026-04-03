"""
Skills database for ATS matching.

HARD_SKILLS: technical skills organized by category.
SOFT_SKILLS: interpersonal/leadership phrases.

Used by jd_parser.py (extract from JD) and ats_scorer.py (match resume vs JD).
spaCy NER supplements this for novel terms not yet in the dict.
"""

# ─────────────────────────────────────────────────────────────────────────────
# HARD SKILLS — case-sensitive acronyms, case-insensitive multi-word phrases
# ─────────────────────────────────────────────────────────────────────────────

HARD_SKILLS: dict[str, list[str]] = {
    # ── Programming Languages ──────────────────────────────────────────────
    "programming": [
        "Python", "SQL", "R", "Scala", "Java", "JavaScript", "TypeScript",
        "Bash", "Shell", "Go", "Rust", "C++", "C#", "MATLAB", "SAS",
        "PySpark", "Spark", "Hive", "HQL", "T-SQL", "PL/SQL", "NoSQL",
    ],

    # ── Data Engineering & Pipelines ──────────────────────────────────────
    "data_engineering": [
        "dbt", "Airflow", "Apache Airflow", "Prefect", "Dagster", "Luigi",
        "Spark", "PySpark", "Kafka", "Apache Kafka", "Flink", "Apache Flink",
        "ETL", "ELT", "data pipeline", "data warehouse", "data lake",
        "data lakehouse", "data modeling", "data architecture", "data mesh",
        "Delta Lake", "Apache Iceberg", "Hudi", "Parquet", "Avro", "ORC",
        "Fivetran", "Stitch", "dlt", "Meltano", "Great Expectations",
        "data quality", "data lineage", "data catalog", "data governance",
        "CDC", "change data capture",
    ],

    # ── Databases ─────────────────────────────────────────────────────────
    "databases": [
        "PostgreSQL", "MySQL", "SQL Server", "Oracle", "SQLite",
        "Snowflake", "BigQuery", "Redshift", "Databricks", "Synapse",
        "MongoDB", "DynamoDB", "Cassandra", "Redis", "Elasticsearch",
        "Neo4j", "ClickHouse", "Druid", "Pinot", "Presto", "Athena",
        "Hive", "HBase", "CockroachDB", "Supabase", "PlanetScale",
        "vector database", "Pinecone", "Weaviate", "Qdrant", "Milvus",
        "ChromaDB", "FAISS", "pgvector",
    ],

    # ── Cloud Platforms ────────────────────────────────────────────────────
    "cloud": [
        "AWS", "GCP", "Azure", "Google Cloud",
        "S3", "EC2", "Lambda", "RDS", "Glue", "EMR", "Kinesis",
        "Redshift", "SageMaker", "Bedrock", "AWS Bedrock",
        "BigQuery", "Dataflow", "Pub/Sub", "Cloud Run", "Vertex AI",
        "Azure ML", "Azure Data Factory", "Azure Databricks", "Synapse",
        "Terraform", "CloudFormation", "CDK",
    ],

    # ── MLOps & DevOps ─────────────────────────────────────────────────────
    "mlops_devops": [
        "Docker", "Kubernetes", "K8s", "Helm",
        "MLflow", "Kubeflow", "Metaflow", "ZenML", "BentoML",
        "CI/CD", "GitHub Actions", "Jenkins", "GitLab CI", "CircleCI",
        "Terraform", "Ansible", "Prometheus", "Grafana", "Datadog",
        "Weights & Biases", "W&B", "DVC", "ClearML", "Comet ML",
        "model registry", "model serving", "model monitoring",
        "feature store", "Feast",
    ],

    # ── Machine Learning / Statistical Modeling ────────────────────────────
    "ml_modeling": [
        "scikit-learn", "XGBoost", "LightGBM", "CatBoost",
        "random forest", "gradient boosting", "decision tree",
        "logistic regression", "linear regression", "SVM",
        "k-means", "DBSCAN", "PCA", "dimensionality reduction",
        "feature engineering", "feature selection", "cross-validation",
        "hyperparameter tuning", "GridSearchCV", "Optuna", "Ray Tune",
        "A/B testing", "hypothesis testing", "statistical modeling",
        "regression", "classification", "clustering", "anomaly detection",
        "time series", "forecasting", "ARIMA", "Prophet", "SARIMA",
        "LSTM", "GRU", "survival analysis", "causal inference",
        "Bayesian", "Monte Carlo",
    ],

    # ── Deep Learning / Neural Networks ───────────────────────────────────
    "deep_learning": [
        "TensorFlow", "PyTorch", "Keras", "JAX", "MXNet",
        "CNN", "RNN", "LSTM", "GRU", "Transformer",
        "BERT", "GPT", "T5", "DistilBERT", "RoBERTa",
        "transfer learning", "fine-tuning", "LoRA", "QLoRA", "PEFT",
        "model distillation", "quantization",
        "computer vision", "image classification", "object detection",
        "YOLO", "ResNet", "VGG", "EfficientNet",
        "speech recognition", "ASR",
    ],

    # ── NLP / LLM ──────────────────────────────────────────────────────────
    "nlp_llm": [
        "NLP", "natural language processing",
        "LLM", "large language model", "language model",
        "LangChain", "LangGraph", "LlamaIndex", "Haystack",
        "RAG", "retrieval augmented generation",
        "embeddings", "vector search", "semantic search",
        "prompt engineering", "prompt tuning", "instruction tuning",
        "RLHF", "DPO", "PPO",
        "Hugging Face", "Transformers", "tokenizer",
        "Claude API", "OpenAI API", "GPT-4", "Claude",
        "text classification", "NER", "named entity recognition",
        "sentiment analysis", "summarization", "question answering",
        "CrewAI", "AutoGen", "AgentOps", "LangSmith", "RAGAS",
        "FastAPI", "agent", "multi-agent",
    ],

    # ── BI & Visualization ─────────────────────────────────────────────────
    "bi_visualization": [
        "Tableau", "Looker", "Power BI", "DAX", "LookML",
        "Metabase", "Mode Analytics", "Superset", "Apache Superset",
        "Grafana", "Kibana", "Redash",
        "Matplotlib", "Seaborn", "Plotly", "Bokeh", "Altair",
        "D3.js", "Dash", "Streamlit",
        "data visualization", "dashboard", "self-serve analytics",
        "KPI", "metrics", "reporting",
    ],

    # ── Product / Analytics Engineering ───────────────────────────────────
    "analytics": [
        "A/B testing", "experimentation", "hypothesis testing",
        "cohort analysis", "funnel analysis", "retention analysis",
        "user segmentation", "customer segmentation",
        "product analytics", "growth analytics", "marketing analytics",
        "attribution modeling", "multi-touch attribution",
        "SQL analytics", "self-serve analytics",
        "Mixpanel", "Amplitude", "Segment", "Google Analytics",
        "Heap", "FullStory",
    ],

    # ── APIs & Backend ─────────────────────────────────────────────────────
    "api_backend": [
        "FastAPI", "Flask", "Django", "REST API", "GraphQL",
        "gRPC", "microservices", "API design", "Swagger", "OpenAPI",
        "Celery", "RabbitMQ", "Redis Queue",
    ],

    # ── Version Control / Collaboration ───────────────────────────────────
    "version_control": [
        "Git", "GitHub", "GitLab", "Bitbucket",
        "Jira", "Confluence", "Notion",
    ],

    # ── CRM / Enterprise ──────────────────────────────────────────────────
    "enterprise": [
        "Salesforce", "HubSpot", "SAP", "Workday", "ServiceNow",
        "Tableau CRM", "Einstein Analytics",
    ],
}

# Flat list for fast membership checks
ALL_HARD_SKILLS: list[str] = [s for skills in HARD_SKILLS.values() for s in skills]


# ─────────────────────────────────────────────────────────────────────────────
# SOFT SKILLS — always case-insensitive phrase match
# ─────────────────────────────────────────────────────────────────────────────

SOFT_SKILLS: list[str] = [
    # Leadership & Management
    "leadership", "team leadership", "people management", "mentoring",
    "coaching", "cross-functional", "cross-functional collaboration",
    "stakeholder management", "executive communication",
    "strategic thinking", "strategic planning",

    # Communication
    "communication", "written communication", "verbal communication",
    "data storytelling", "storytelling", "presentation skills",
    "technical writing", "documentation",

    # Collaboration
    "collaboration", "teamwork", "partnership",
    "relationship building", "influencing",

    # Problem Solving
    "problem solving", "analytical thinking", "critical thinking",
    "root cause analysis", "troubleshooting", "debugging",
    "systems thinking",

    # Project Management
    "project management", "program management", "agile", "scrum",
    "kanban", "sprint planning", "prioritization", "roadmap",
    "delivery", "execution",

    # Business Acumen
    "business acumen", "business intelligence", "business impact",
    "data-driven", "data-driven decision making", "ROI",
    "cost reduction", "revenue growth", "go-to-market",

    # Adaptability
    "fast-paced", "ambiguity", "ownership", "accountability",
    "self-starter", "proactive", "detail-oriented", "attention to detail",

    # Research
    "research", "experimentation", "innovation", "continuous learning",
]
