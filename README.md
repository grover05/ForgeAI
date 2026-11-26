# ForgeAI — The Agent That Builds Agents

ForgeAI is an autonomous meta-agent pipeline built for the OceanAI Jr. GenAI Engineer recruitment assessment.

Given a one-paragraph agent brief and a folder or upload of reference documents (PDF, TXT, MD, CSV), ForgeAI autonomously extracts structured requirements, verifies factual groundability, selects required operational tools, generates a declarative agent definition, creates a 20+ test evaluation suite, runs the agent, critiques failures, applies targeted repairs across up to 3 optimization iterations, and produces an audit report.

It is designed to work with unseen briefs and document collections with zero hard-coded domain assumptions.

---

## Architecture Pipeline

```mermaid
flowchart TD
    A["Agent Brief + Documents"] --> B["Intake Interviewer"]
    B --> C["Structured Requirements\n(scope, audience, tone, must_answer, must_refuse)"]
    C --> D["Groundability Guard\n(flags unsupported gaps)"]
    D --> E["Tool Selector\n(explainable minimal selection)"]
    E --> F["Agent Generator\n(declarative YAML/JSON spec)"]
    F --> G["Automatic Eval Generator\n(>= 20 cases across 5 types)"]
    G --> H["Agent Runner Runtime"]
    H --> I["Hybrid Judge\n(fact coverage, grounding, refusal check)"]
    I --> J["Failure Classifier\n(retrieval_miss, prompt_defect, hallucination, wrong_refusal)"]
    J --> K["Targeted Critic-Optimizer Loop\n(max 3 iterations with audit trail)"]
    K --> L["Final Quality Report & Packaging"]
```

---

## Core Engineering Components

### 1. Intake Interviewer (`src/intake/`)
- Ingests the natural-language brief and uploaded document headers.
- Identifies critical ambiguities and asks **at most 5 clarification questions** only when necessary.
- Outputs structured requirements following a strict Pydantic schema: `scope`, `audience`, `tone`, `must_answer`, `must_refuse`, `required_capabilities`, and `unsupported_requirements`.

### 2. Groundability Guard (`src/groundability/`)
- Evaluates whether the uploaded documents contain verifiable facts supporting the requested capabilities.
- Categorizes requirements into `supported`, `partially_supported`, and `unsupported`.
- Flags missing knowledge gaps so the system never silently produces an agent that hallucinates unsupported knowledge.

### 3. Explainable Tool Registry (`src/tools/`)
Contains 4 discrete, safe tools:
1. `csv_lookup`: Filter and search structured records in tabular CSV files.
2. `calculator`: Safe arithmetic evaluation via Python AST (`ast.parse` and operator mapping, preventing arbitrary code execution).
3. `current_date`: Returns the current real-world date and day of week.
4. `weather_lookup`: Live marine/port weather reports via keyless public Open-Meteo HTTP API.

**Tool Selection Logic:** Evaluates requirements and document types to select *only* necessary tools with an explicit rationale:
- *HR Policy Agent* receives zero math/weather/CSV tools.
- *Procurement Agent* receives `csv_lookup` (for parts catalog) and `calculator` (for order totals).

### 4. Retrieval & Ingestion Engine (`src/retrieval/`)
- Parses PDF (`pypdf`), CSV, Markdown, and TXT files.
- Employs a pure Python/NumPy BM25 scoring algorithm to prevent OpenMP / C++ runtime thread contention on Windows and Linux sandboxes.
- Sliding window chunker with configurable `chunk_size` and `chunk_overlap`.
- Preserves fine-grained document and chunk metadata (`doc_name`, `chunk_id`, character offsets) for strict citation verification.

### 5. Automatic Eval Generator (`src/evaluator/`)
- Generates at least 20 evaluation cases directly from uploaded documents.
- Spans 5 distinct test types:
  - **Answerable:** Factual questions with explicit expected source documents and expected facts.
  - **Refusal / Out-of-Scope:** Queries touching restricted, personal, or legal advice where `should_refuse=True`.
  - **Ambiguous:** Broad or underspecified questions testing scope qualification.
  - **Multi-Document:** Inquiries requiring synthesis across two or more separate uploaded documents.
  - **Edge Cases:** Extreme quantities, negative numbers, non-existent identifiers, or calendar boundary cases.

### 6. Generic Agent Runner (`src/runner/`)
- Generic execution runtime capable of loading **any** generated `AgentDefinition`.
- Pipeline:
  1. Scope & Refusal check against forbidden topics.
  2. Automated invocation of approved tools when detected in query.
  3. Dynamic BM25 retrieval of top-k passages.
  4. System prompt enforcement and citation formatting (`[Source: DocumentName]`).

### 7. Hybrid Judge & Failure Classifier (`src/judge/`)
- Combines deterministic checks with semantic evaluation to resist LLM evaluator biases (verbosity bias, position bias, self-preference):
  - Refusal adherence check (0.35 weight).
  - Exact/token fact coverage check (0.55 weight).
  - Source document validity check (0.35 weight).
  - Anti-verbosity penalty against ungrounded rambling (0.15 penalty).
- **Failure Classifier** categorizes every failed test into:
  - `retrieval_miss`: Relevant facts were not present in top-k retrieved passages.
  - `prompt_defect`: Passages had the facts, but prompt instructions failed to extract them.
  - `hallucination`: Answer made ungrounded assertions not found in context.
  - `wrong_refusal`: False-positive refusal on an in-scope question, or failure to decline out-of-scope advice.

### 8. Targeted Critic-Optimizer Loop (`src/optimizer/`)
- Executes: **Evaluate -> Diagnose Failures -> Apply Targeted Repair -> Re-evaluate**.
- Maximum 3 iterations. Never regenerates the entire agent blindly:
  - `retrieval_miss` -> Increases `top_k` (e.g. 3 -> 5 -> 7) and chunk overlap, rebuilding index.
  - `wrong_refusal` -> Injects policy calibration directives clarifying allowable document facts vs forbidden external legal counsel.
  - `hallucination` -> Injects strict negative grounding constraints and speculation prohibitions.
  - `prompt_defect` -> Injects entity extraction directives.
- Preserves a complete audit trail recording score before, changes applied, engineering rationale, targeted failure IDs, and score after.

### 9. Honest Reporting (`src/reporting/`)
- Generates an unvarnished Markdown report detailing baseline vs final score, iteration trajectories, diagnosed failure breakdowns, and genuine system limitations.
- Does not fabricate 100% scores.

---

## Two Complete Demonstrations

### Demo A: HR Policy Assistant
- **Brief:** *"Create an assistant for employees that answers HR policy questions using company documents and refuses unsupported personal or legal advice."*
- **Documents:** `leave_policy.txt`, `remote_work_policy.txt`, `code_of_conduct.txt`.
- **Selected Tools:** None (no math/weather/CSV tools needed).
- **Artifacts:** Preserved in `demos/hr_agent/`:
  - `requirements.json`
  - `groundability_report.json`
  - `agent_definition.json` & `agent_definition.yaml`
  - `evals.json` (25 evaluation cases)
  - `iteration_logs.json`
  - `quality_report.md` (76.0% grounded accuracy)

### Demo B: Ship Spare Parts / Procurement Assistant
- **Brief:** *"Create an assistant that helps procurement staff identify spare parts, retrieve supplier information and calculate order totals."*
- **Documents:** `parts_catalog.csv`, `supplier_agreements.txt`.
- **Selected Tools:** `csv_lookup` and `calculator`.
- **Artifacts:** Preserved in `demos/procurement_agent/`:
  - `requirements.json`
  - `groundability_report.json`
  - `agent_definition.json` & `agent_definition.yaml`
  - `evals.json` (24 evaluation cases)
  - `iteration_logs.json`
  - `quality_report.md` (59.4% grounded accuracy with diagnosed tabular row synthesis limitations)

---

## Bonus Features

1. **Regression Testing Mode (`src/regression/`):**
   - When documents or prompts are updated, re-runs the previous evaluation suite against the new agent to detect backward-compatibility regressions.
2. **Early Stopping:**
   - Stops the optimization loop if score >= 90% or if score delta across iterations drops below 1%.

---

## Project Structure

```
forgeai/
├── src/
│   ├── intake/            # Intake interviewer & clarification logic
│   ├── groundability/     # Factual grounding verification & gap analysis
│   ├── generator/         # Declarative agent specification generator
│   ├── tools/             # Tool registry & explainable tool selector
│   ├── retrieval/         # Multi-format ingestion & pure-Python BM25 indexer
│   ├── evaluator/         # Automatic eval case synthesis (min 20 cases)
│   ├── runner/            # Generic execution runtime for any AgentDefinition
│   ├── judge/             # Hybrid deterministic judge & failure classifier
│   ├── optimizer/         # Targeted Critic-Optimizer loop with audit trail
│   ├── reporting/         # Quality & performance report generator
│   ├── regression/        # Regression testing engine
│   ├── models.py          # Pydantic data schemas
│   ├── llm.py             # LLM client with zero-key deterministic fallback
│   └── pipeline.py        # Master ForgeAI pipeline orchestrator
├── prompts/               # Prompt templates for intake, evals, generation
├── demos/
│   ├── hr_agent/          # Complete generated artifacts for Demo A
│   └── procurement_agent/ # Complete generated artifacts for Demo B
├── tests/                 # 15 unit and integration tests
├── scripts/
│   └── generate_demos.py  # Automation script to reproduce demo runs
├── app.py                 # Streamlit UI
├── requirements.txt       # Dependencies
├── .env.example           # Environment template
└── README.md
```

---

## Setup & Running

### 1. Prerequisites
- Python 3.10+ (tested on Python 3.13)
- Git

### 2. Installation
```bash
git clone https://github.com/grover05/ForgeAI.git
cd ForgeAI
python -m pip install -r requirements.txt
```

### 3. Environment Variables (Optional)
ForgeAI includes a zero-cost deterministic fallback engine that runs offline out of the box without API keys. To connect a cloud LLM, copy `.env.example`:
```bash
cp .env.example .env
```
Set your key:
```env
OPENAI_API_KEY=your_key_here
# Or use Groq / Ollama / OpenRouter
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

### 4. Launch the Streamlit UI
```bash
streamlit run app.py
```

### 5. Run the Test Suite
```bash
python -m pytest tests -v
```
All 15 tests verify:
- Detection of supported vs unsupported requirements
- Explainable tool selection
- Document chunking and BM25 retrieval
- 20+ eval case generation and schema adherence
- Generic agent runner execution and refusal gating
- Hybrid judge scoring and root-cause failure classification
- Targeted optimizer repair loop and max-iteration constraints
- Zero domain hard-coding in generic source code
- End-to-end execution on an unseen aerospace domain

---

## Known Limitations

1. **Chunk Boundary Fragmentation:** Provisions spanning multiple non-contiguous sections may suffer when facts are separated by more than the configured chunk window.
2. **Lexical / BM25 Vocabulary Gaps:** Highly synonymous terminology (e.g., 'remuneration' vs 'pay') relies on token co-occurrence in small local contexts when running without dense embeddings.
3. **Tabular Aggregation Scale:** Complex queries requiring aggregation across 50+ CSV rows are constrained by top-k passage retrieval windows.
4. **Refusal Boundary Tension:** Strict refusal rules can occasionally flag borderline edge cases where users ask hypothetical questions that resemble legal or personal advice.

---

## Public Deployment

- **Documentation & Landing Page (GitHub Pages):** [https://grover05.github.io/ForgeAI/](https://grover05.github.io/ForgeAI/)
- **GitHub Repository:** [https://github.com/grover05/ForgeAI](https://github.com/grover05/ForgeAI)
- **Streamlit Community Cloud Deployment:**
  You can deploy the app in one click to Streamlit Community Cloud:
  1. Open [share.streamlit.io](https://share.streamlit.io)
  2. Select Repository: `grover05/ForgeAI`, Branch: `main`, Main file path: `app.py`
  3. Click **Deploy!** (or visit the hosted application link in the repository header).
