# AutoQA-MAS: Autonomous Website End-to-End Testing with LLM-Based Multi-Agent Systems

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.20775694.svg)](https://doi.org/10.5281/zenodo.20775694)

Source code, agent prompts, evaluation tool, and raw results data for the ECML-PKDD 2026 paper:

> **AutoQA-MAS: An LLM-Based Multi-Agent System for Autonomous Website End-to-End Testing**  
> Adriana-Simona Mihaita and Kai Sor, University of Technology Sydney

---

## Overview

AutoQA-MAS is a multi-agent system that autonomously executes and documents website end-to-end (E2E) test cases using Large Language Models. Four specialised agents collaborate through a shared data pool:

| Agent | Role |
|-------|------|
| **Web Agent** | Navigates the browser, executes test steps via DOM analysis, reports functional bugs |
| **Vision Agent** | Analyses screenshots for visual defects (layout errors, broken images, formatting issues) |
| **Accessibility Agent** | Audits WCAG 2.1 Level AA compliance from HTML and screenshots |
| **Report Agent** | Deduplicates and consolidates findings into a structured QA report |

The system was evaluated on [AcademyBugs](https://academybugs.com), a controlled e-commerce platform with 25 planted bugs, across 90 test case executions using OpenAI GPT-4o-mini, Google Gemini 2.5 Flash, and Anthropic Claude Sonnet 4.6.

---

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/Future-Mobility-Lab/Kai_AutoQA_MAS_Autonomous_Website_Testing.git
cd Kai_AutoQA_MAS_Autonomous_Website_Testing
pip install -r requirements.txt
playwright install
```

### 2. Configure API keys

```bash
cp .env.example .env
# Edit .env and fill in your API keys
```

Your `.env` should contain:
```
OPENAI_API_KEY=your-openai-key
GOOGLE_API_KEY=your-google-key
ANTHROPIC_API_KEY=your-anthropic-key
```

---

## Running Test Cases

Edit `main.py` to select a provider and test mode, then run:

```bash
python main.py
```

### Choose a provider

```python
provider = "openai"    # OpenAI GPT models
provider = "gemini"    # Google Gemini
provider = "claude"    # Anthropic Claude
```

### Run a single test case

```python
await run_single("cart", arg_str="run_1", provider=provider)
```

### Run all test cases (batch)

```python
await run_all(arg_str="run_1", provider=provider)
```

### Run with a custom natural language prompt

```python
await run_prompt(
    "Navigate to the homepage and verify all product images load correctly.",
    test_case_name="image_check",
    provider=provider
)
```

---

## Project Structure

```
.
├── main.py                        # Entry point
├── serve_viewer.py                # Local server for the evaluation viewer
├── requirements.txt
├── .env.example                   # API key template
│
├── agent/
│   ├── web_agent.py               # Web Agent (browser interaction + bug detection)
│   ├── vision_agent.py            # Vision Agent (screenshot analysis)
│   ├── accessibility_agent.py     # Accessibility Agent (WCAG 2.1 AA)
│   ├── reporter_agent.py          # Report Agent (deduplication + consolidation)
│   ├── my_controller.py           # Browser-use controller
│   ├── AgentOutput.py             # Agent output structures
│   ├── console_reporter.py        # Console logging
│   ├── evaluation_metrics.py      # Metrics computation
│   ├── evaluation_tool.py         # Evaluation utilities
│   ├── output_schema/
│   │   └── test_execution_schema.py   # Pydantic schemas
│   └── tools/
│       ├── bug_report_tool.py     # Bug reporting tool (used by Web Agent)
│       └── README.md
│
├── models/
│   └── task_model.py              # Task data model
│
├── test_case_input/
│   ├── __init__.py
│   └── simple_test_case.py        # 10 predefined test cases used in the paper
│
├── results/                       # Raw experimental results (JSON)
│   └── {test_case}_{run}/
│       ├── test_case.json         # Raw execution data (steps, bugs, screenshots refs)
│       ├── report.json            # Compiled QA report
│       └── bug_report.json        # Bug log
│
└── evaluation_tool.html           # Human evaluation interface
    metrics_dashboard.html         # Metrics dashboard
    test_case_viewer.html          # Test case viewer
    test_case_report_viewer.html   # Report viewer
```

---

## Output Per Test Run

Each execution creates a timestamped folder under `results/`:

```
results/{test_case_name}_{timestamp}/
├── test_case.json      # All steps, bugs, and artifact paths
├── report.json         # Final deduplicated QA report
├── bug_report.json     # Separate bug log
├── session.mp4         # Video recording of the browser session
├── screenshots/        # Per-step browser screenshots
└── html_snapshots/     # Per-step HTML DOM snapshots
```

> Note: `screenshots/`, `html_snapshots/`, and `session.mp4` are excluded from this repository due to size. The JSON files containing all structured results data are included under `results/`.

---

## Human Evaluation Tool

Open `evaluation_tool.html` in a browser (or serve it locally):

```bash
python serve_viewer.py
```

The tool lets evaluators load a `report.json`, validate reported bugs (true/false positives), assess severity accuracy, mark duplicates, and check WCAG criterion accuracy. Computed metrics include Bug Precision, Recall, F1, Severity Accuracy, and Accessibility Issue Precision.

---

## Bug Severity Classification

| Level | Category | Description |
|-------|----------|-------------|
| 1 | Critical | System unusable, data loss risk |
| 2 | Major | Core feature broken |
| 3 | Moderate | Non-critical functionality affected |
| 4 | Minor | Small usability issue |
| 5 | Cosmetic | Visual imperfection only |

---

## Data Availability

Full experimental artifacts (368 screenshots and 243 HTML snapshots from all 57 test runs) are deposited on Zenodo:

> Mihaita, A.-S. & Sor, K. (2026). *AutoQA-MAS: Full Experimental Results Dataset — Screenshots and HTML Snapshots*. Zenodo. https://doi.org/10.5281/zenodo.20775694

The JSON results included in this repository (`results/*/report.json`, `bug_report.json`, `test_case.json`) contain all structured data used to compute the metrics reported in the paper.

---

## Citation

If you use this code or data in your research, please cite:

```bibtex
@inproceedings{mihaita2026autoqamas,
  title     = {AutoQA-MAS: An LLM-Based Multi-Agent System for Autonomous Website End-to-End Testing},
  author    = {Mihaita, Adriana-Simona and Sor, Kai},
  booktitle = {Proceedings of the European Conference on Machine Learning and Principles and Practice of Knowledge Discovery in Databases (ECML-PKDD)},
  year      = {2026}
}
```

---

## License

This project is released for research purposes. See [LICENSE](LICENSE) for details.
