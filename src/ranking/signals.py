"""Text signals shared by the baseline and feedback rankers."""

from __future__ import annotations

import re


# Keep ambiguous words (Go, R, Excel, etc.) out of free-text matching.
SKILLS = {
    "python", "sql", "java", "javascript", "typescript", "c++", "c#", "rust",
    "kotlin", "scala", "matlab", "bash", "html", "css", "react", "node.js",
    "fastapi", "django", "graphql", "rest apis", "software engineering",
    "aws", "azure", "google cloud", "docker", "kubernetes", "linux", "git",
    "ci/cd", "terraform", "airflow", "spark", "kafka", "postgresql", "mongodb",
    "redis", "distributed systems", "embedded systems", "data structures", "algorithms", "software design",
    "pytorch", "tensorflow", "scikit-learn", "pandas", "numpy", "machine learning",
    "deep learning", "generative ai", "natural language processing", "computer vision",
    "reinforcement learning", "generative modeling", "imitation learning", "world models",
    "sequence modeling", "video prediction",
    "recommendation systems", "llm", "vlm", "simulation", "data analysis", "statistics",
    "data visualization", "a/b testing", "etl", "tableau", "power bi", "google analytics",
    "market research", "financial modeling", "accounting", "valuation", "risk management",
    "figma", "user research", "wireframing", "prototyping", "seo", "email marketing",
    "content strategy", "brand strategy", "social media strategy", "clinical research",
    "eda", "electronic design automation", "cadence", "cam 350", "pcb", "vba", "tcl",
    "verilog", "systemverilog", "vhdl", "fpga", "rtl", "eda tools", "physical design",
    "cuda", "ros", "ros 2", "opencv", "solidworks", "catia", "creo", "gd&t", "autocad",
    "powerpoint", "financial reporting", "financial analysis", "gaap", "bloomberg terminal",
    "social media marketing", "copywriting", "paid search", "google ads", "salesforce",
    "bioinformatics", "biostatistics", "epidemiology", "policy analysis", "legal research",
    "spring boot", "junit", "flask", "pytest", "sqlalchemy", "sqlite", "mysql", "swift",
    "dbt", "snowflake", "databricks", "data modeling", "data validation", "data pipelines",
    "feature engineering", "experiment design", "image segmentation", "regression analysis",
    "model evaluation", "matplotlib", "transformers", "prompt engineering",
    "virtuoso", "finite element analysis", "ansys", "cnc machining", "3d printing",
    "variance analysis", "discounted cash flow analysis", "corporate finance", "competitive analysis",
    "canva", "instagram", "usability testing", "interaction design", "web accessibility",
    "project management", "program management", "business strategy", "public speaking",
}

SKILL_ALIASES = {
    "electronic design automation": "eda",
    "eda tools": "eda",
    "ros2": "ros 2",
    "printed circuit board": "pcb",
    "ms excel": "excel",
    "microsoft excel": "excel",
    "ml": "machine learning",
    "generative modelling": "generative modeling",
    "sequence modelling": "sequence modeling",
    "machine-learning": "machine learning",
    "torch": "pytorch",
    "pytorch lightning": "pytorch",
    "stats": "statistics",
    "statistical analysis": "statistics",
    "recsys": "recommendation systems",
    "recommender systems": "recommendation systems",
    "recommendation system": "recommendation systems",
    "recommendation engine": "recommendation systems",
    "analytics": "data analysis",
    "software engineer": "software engineering",
    "software engineering intern": "software engineering",
    "software development": "software engineering",
    "vision language model": "vlm",
    "vision language models": "vlm",
    "large language model": "llm",
    "large language models": "llm",
    "llms": "llm",
    "vlms": "vlm",
    "nlp": "natural language processing",
    "sklearn": "scikit-learn",
    "pyspark": "spark",
    "postgres": "postgresql",
    "nodejs": "node.js",
    "react.js": "react",
    "rest api": "rest apis",
    "apache airflow": "airflow",
    "apache spark": "spark",
    "apache kafka": "kafka",
    "data modelling": "data modeling",
    "data pipeline": "data pipelines",
    "google cloud platform": "google cloud",
    "gcp": "google cloud",
    "amazon web services": "aws",
    "finetuning": "fine-tuning",
    "fine-tuning": "fine-tuning",
    "fine tuning": "fine-tuning",
    "fea": "finite element analysis",
    "dcf analysis": "discounted cash flow analysis",
    "golang": "go",
}

# Match once, longest phrase first. Replacing substrings in sequence can turn
# "laws" into AWS, "enrollment" into LLM, or "pytorch" into "pypytorch".
_SKILL_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(term) for term in sorted(SKILLS.union(SKILL_ALIASES), key=lambda t: (-len(t), t)))
    + r")(?!\w)"
)


def canonical_skill(skill: str) -> str:
    normalized = " ".join(skill.lower().split())
    # In a job description, "CV" often refers to a document, not a skill.
    if normalized == "cv":
        return "computer vision"
    return SKILL_ALIASES.get(normalized, normalized)


def extract_skills(text: str) -> set[str]:
    normalized = " ".join(text.lower().split())
    found = {SKILL_ALIASES.get(term, term) for term in _SKILL_PATTERN.findall(normalized)}
    # Cadence and SKILL are EDA terms only in their technical context.
    if "cadence" in found and not re.search(r"\b(?:Cadence|EDA|eda|PCB|Virtuoso|OrCAD)\b", text):
        found.discard("cadence")
    if re.search(r"\bSKILL\b", text) and re.search(r"\b(?:scripting|language|programming|cadence|eda)\b", normalized):
        found.add("skill")
    if re.search(r"\bExcel\b(?!\s+(?:in|at|as)\b)", text):
        found.add("excel")
    # Single letters and 'Go' are too ambiguous outside a language list.
    for language in re.findall(r"(?<![\w&])(?:Go|R|C)(?![\w+#&])", text):
        if re.search(r"\b(?:Python|Java|SQL|Rust|MATLAB|Scala|C\+\+|programming|languages?)\b", text):
            found.add(language.lower())
    return found


def normalize_words(text: str) -> str:
    """Pad words for exact phrase checks across common ATS separators."""
    words = re.findall(r"\w+(?:&\w+)?", text.lower())
    return " " + " ".join(words) + " "


def role_tokens(text: str) -> set[str]:
    text = re.sub(r"\bco[- ]?op\b", " ", text.lower())
    words = normalize_words(text).replace(" ml ", " machine learning ")
    words = words.replace(" data science ", " data scientist ")
    words = words.replace(" front end ", " frontend ").replace(" back end ", " backend ")
    return {
        "engineer" if word in {"developer", "engineering"} else word
        for word in words.split()
        if word not in {"intern", "internship", "summer", "fall", "winter", "spring", "and", "in"}
        and not word.isdigit()
    }


# V4 shares canonical IDs between the profile picker, document reader and job
# requirements. Labels are data, not product-specific scoring rules.
_V4_LABELS = {
    label.lower(): label
    for group in (
        "JavaScript|TypeScript|C++|C#|Go|R|C|Ruby|PHP|SQL|MATLAB|CI/CD|HTML|CSS|ETL|AWS|VBA|PowerPoint",
        "REST APIs|GraphQL|Vue|Angular|Svelte|Next.js|Node.js|Express|FastAPI|Browser Performance|Tailwind CSS",
        "iOS|Android|React Native|SwiftUI|Xcode|XCTest|Core Data|TestFlight|UIKit|Objective-C|Android Studio",
        "Flutter|Unity|Unreal Engine|AR/VR|Game Design|Gameplay Programming|Mobile Analytics",
        "Selenium|Cypress|Playwright|Postman|Jest|JUnit|pytest|Jira|Test Automation|Manual Testing",
        "Regression Testing|Integration Testing|Unit Testing|Software Testing|Test Cases|QA Automation",
        "GitHub Actions|Grafana|Prometheus|Jenkins|Ansible|Bash|PowerShell|Windows Server|Active Directory",
        "Network Security|Application Security|Cloud Security|Threat Modeling|Incident Response",
        "Penetration Testing|Identity and Access Management|Operating Systems|Wireshark|Splunk|SIEM",
        "PostgreSQL|SQLite|MySQL|MongoDB|dbt|SQLAlchemy|A/B Testing|Data Cleaning|Power BI|Google Sheets",
        "Looker|Amplitude|Mixpanel|Salesforce Analytics|Dashboarding|KPI Reporting|Forecasting|PivotTables",
        "LLM|VLM|PyTorch|TensorFlow|Scikit-learn|NumPy|OpenCV|CUDA|ggplot2|RStudio|Jupyter|SAS|SPSS",
        "EDA|SKILL|CAM 350|Tcl|SystemVerilog|VHDL|FPGA|RTL|PCB|PCB Layout|KiCad|LTspice|Digital Logic",
        "Soldering|Oscilloscope|Digital Multimeter|STM32|FreeRTOS|UART|SPI|I2C|RTOS|Microcontrollers",
        "ROS|ROS 2|SolidWorks|CATIA|GD&T|AutoCAD|ANSYS|CNC Machining|3D Printing|Building Information Modeling",
        "AutoCAD Civil 3D|ArcGIS Pro|ArcGIS|QGIS|Revit|Surveying|Cost Estimation|Technical Drawing|GIS",
        "CRM|HubSpot|Zendesk|Cold Calling|Lead Generation|Product Demonstrations|Email Outreach",
        "SEO|SEM|Lifecycle Marketing|Demand Generation|Sales Prospecting|Account Management|Customer Success",
        "Pricing Analysis|Go-to-Market|Vendor Management|Process Improvement|Product Management|Roadmapping",
        "FP&A|GAAP|Investment Research|Portfolio Analysis|Actuarial Analysis|Econometrics|QuickBooks",
        "Bank Reconciliations|Accounts Payable|Accounts Receivable|Bookkeeping|General Ledger",
        "Survey Design|Interviewing|Accessibility|Design Systems|Information Architecture|Visual Design|Service Design",
        "Workday|Qualtrics|Interview Scheduling|Onboarding|Recruiting|Applicant Tracking Systems|Payroll|HRIS",
        "Lab Techniques|PCR|Cell Culture|Scientific Writing|Data Collection|Literature Review|Regulatory Affairs",
        "HIPAA|Public Health|Field Observation|Species Identification|Microscopy|Gel Electrophoresis|Pipetting",
        "Westlaw|LexisNexis|Client Intake|Legal Writing|Bluebook Citation|Microsoft Word|Contract Review",
        "Community Outreach|Grant Writing|Media Relations|Social Media|Stakeholder Management|Advocacy|Government Affairs",
        "Inventory Management|Quality Control|Lean Six Sigma|Warehouse Operations|Business Operations|SAP|ERP",
        "Demand Forecasting|Inventory Control|Supplier Management|Production Planning|Procurement",
        "Curriculum Design|Instructional Design|Tutoring|Program Evaluation|Volunteer Coordination",
        "Fundraising|Nonprofit Operations|Community Programs|Event Planning",
    )
    for label in group.split("|")
}
# Broad nouns are useful when a person lists them as skills. Their presence
# in an arbitrary degree, team name, or company description is weak evidence.
_LIST_ONLY = frozenset({
    "audit", "tax", "writing", "editing", "operations", "biology", "chemistry", "logistics", "supply chain",
    "accessibility", "manufacturing", "scheduling", "recruiting", "interviewing", "tutoring", "social media",
    "onboarding", "procurement", "advocacy",
})
_V4_ALIASES = {
    "js": "javascript", "vue.js": "vue", "express.js": "express", "nextjs": "next.js",
    "objective c": "objective-c", "tailwindcss": "tailwind css",
    "pivot table": "pivottables", "pivot tables": "pivottables", "pivottable": "pivottables",
    "test case": "test cases", "automated testing": "test automation", "unit tests": "unit testing",
    "microsoft powerpoint": "powerpoint", "ms word": "microsoft word",
    "identity & access management": "identity and access management", "i²c": "i2c",
    "microcontroller": "microcontrollers", "oscilloscopes": "oscilloscope", "digital multimeters": "digital multimeter",
    "pcb design": "pcb layout", "civil 3d": "autocad civil 3d", "cost estimates": "cost estimation",
    "bank reconciliation": "bank reconciliations", "product demonstration": "product demonstrations",
    "schedule interviews": "interview scheduling", "scheduling interviews": "interview scheduling",
    "bluebook citations": "bluebook citation", "field observations": "field observation",
}


def canonical_skill_v4(skill: str) -> str:
    """Normalize an explicit skill name. Free text still needs contextual matching."""
    key = canonical_skill(skill)
    return _V4_ALIASES.get(key, key)


V4_SKILLS = frozenset(canonical_skill_v4(k) for k in SKILLS | _V4_LABELS.keys() | _LIST_ONLY
                      | SKILL_ALIASES.keys() | _V4_ALIASES.keys())


def skill_label_v4(canonical: str) -> str:
    canonical = canonical_skill_v4(canonical)
    return _V4_LABELS.get(canonical, canonical.title())


_V4_TERMS = V4_SKILLS.union(SKILL_ALIASES, _V4_ALIASES) - {"go", "c", "r", "skill", "excel", "cadence"}
_V4_PATTERN = re.compile(
    r"(?<!\w)(?:"
    + "|".join(re.escape(term) for term in sorted(_V4_TERMS, key=lambda t: (-len(t), t)))
    + r")(?!\w)"
)
_LANGUAGE = re.compile(r"(?<![\w&-])(?:Go|R|C)(?![\w+#&-])")
_LANGUAGE_CONTEXT = re.compile(
    r"\b(?:python|java|sql|rust|matlab|scala|programming|coding|languages?|firmware|stm32|ggplot2|rstudio|"
    r"statistics|microcontrollers?|golang|embedded)\b|C\+\+", re.I,
)
_CAPITALIZED = {
    "express", "unity", "react", "swift", "spark", "flask", "workday", "ruby", "rust", "sap", "sas", "sem",
}


def extract_skills_v4(text: str, *, skill_list: bool = False) -> set[str]:
    """Return canonical evidence. Avoid counting a phrase and its components twice."""
    text = " ".join(text.split())
    normalized = text.lower()
    found = set()
    for match in _V4_PATTERN.finditer(normalized):
        term = match[0]
        skill = canonical_skill_v4(term)
        if not skill_list and skill in _LIST_ONLY:
            continue
        if not skill_list and term in _CAPITALIZED and text[match.start():match.end()].islower():
            continue
        found.add(skill)
    if re.search(r"\bExcel\b(?!\s+(?:in|at|as)\b)", text) or (skill_list and re.search(r"\bexcel\b", normalized)):
        found.add("excel")
    if re.search(r"\bcadence\b", normalized) and (skill_list or re.search(r"\b(?:EDA|PCB|Virtuoso|OrCAD)\b", text, re.I)):
        found.add("cadence")
    if re.search(r"\bSKILL\b", text) and (skill_list or re.search(
            r"\b(?:scripting|language|programming|cadence|eda)\b", normalized)):
        found.add("skill")
    for match in _LANGUAGE.finditer(text):
        if match[0] == "Go" and re.match(r"\s+(?:to|the|beyond|above|for|from|through|into)\b", text[match.end():], re.I):
            continue
        near = text[max(0, match.start() - 60):match.end() + 60]
        if skill_list or _LANGUAGE_CONTEXT.search(near) or text == match[0]:
            found.add(match[0].lower())
    return found
