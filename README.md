# Talent Market Scout

A human-in-the-loop **LangGraph + LangChain** agent that turns a hiring request into an evidence-backed talent market brief powered by the **Adzuna Jobs API**.

**Core principle — "Show me the proof":** Python computes every count, percentile, skill frequency, confidence tag, and hiring outlook, attaching exact Adzuna `posting_ids` to every number. The LLM only clarifies ambiguity, plans/executes searches, summarizes qualitative themes, and writes prose verified deterministically against code-computed `stats`.

---

## Architecture

```
START -> intake -> check_clarity
check_clarity --unclear--> ask_user (interrupt) -> check_clarity
check_clarity --clear----> plan_search -> approve_plan (interrupt) -> fetch_agent <-> tools (Adzuna)
fetch_agent -> clean_dedupe
clean_dedupe --too few & retries < 2--> broaden -> fetch_agent
clean_dedupe --0 postings after retries--> insufficient_brief -> END
clean_dedupe --enough or retries used--> analyse_batch (Send, parallel) -> merge_stats -> write_brief -> verify_numbers -> END
```

- **Checkpointer & Long-Term Memory:** `MemorySaver` checkpoints paused threads (`ask_user`, `approve_plan`), resumed via `Command(resume=...)`. `SqliteStore` (`app/store.py`) persists user preferences (such as preferred currency) across runs.
- **Data Source:** All job postings come from the **Adzuna Jobs API** (`in` for India, `us` for US/Texas, `gb` for UK), with disk caching, `429`/timeout exponential backoff, and strict exclusion of `salary_is_predicted = 1` from pay statistics.

---

## Setup (Fresh Clone)

### 1. Prerequisites
- **Python 3.11+** (tested on Python 3.13)
- An **Adzuna Developer** account (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`)
- A **Google Gemini API key** (`GEMINI_API_KEY`)

### 2. Install Dependencies
Using `uv` (recommended) or `pip`:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your keys (never commit `.env`):

```bash
cp .env.example .env
```

Required keys in `.env`:
- `GEMINI_API_KEY`
- `PRIMARY_MODEL` (default: `gemini-3.5-flash`)
- `FALLBACK_MODEL` (default: `gemini-3.5-flash-lite`)
- `ADZUNA_APP_ID`
- `ADZUNA_APP_KEY`

---

## Running the Agent

### Web Control Room (FastAPI + SSE)
```bash
uvicorn app.api:app --reload
```
Open `http://127.0.0.1:8000` in your browser:
- **Request:** Mad-libs bar (`"I need a [role] in [place], [seniority], [mode]"`)
- **Flight Recorder:** Live LangGraph node execution stream over SSE
- **Clarify & Plan Approval:** Interactive pause/resume cards on the same `thread_id`
- **Brief & Proof Drawer:** Hover or focus any number/skill/insight to preview supporting Adzuna postings; click to pin the proof drawer; drag the Offer Percentile Slider; export `.md` or `.json`

### Terminal CLI (No UI)
Clear request:
```bash
python scripts/smoke_phase_d.py --role "Data Analyst" --location "Bangalore"
```

Ambiguous request (interactive pause/resume):
```bash
python scripts/smoke_phase_d.py --role "Engineer" --location "Texas"
```

### Run Tests
```bash
pytest -v
```

---

## Sample Runs
Pre-generated sample outputs from live runs are included in `samples/`:
- `samples/data_analyst_bangalore.md` & `samples/data_analyst_bangalore.json` (clear request, straight through)
- `samples/engineer_texas.md` & `samples/engineer_texas.json` (ambiguous request, paused at `ask_user` and resumed on the same thread)

---

## Known Limitations (Honest Assessment)
1. **Snippet-only descriptions:** Adzuna's search endpoint returns truncated job description snippets rather than full pages (we do not scrape external sites). Skill frequencies are therefore reported with explicit coverage (`"skills visible in X of N postings"`).
2. **Sparse salary disclosure:** In markets like India (`in`) or certain US tech roles, many postings omit pay or rely on Adzuna's ML estimates (`salary_is_predicted = 1`). Predicted salaries are excluded, and no pay band is shown when fewer than 5 disclosed salaries remain.
3. **Demand-side outlook only:** Job postings measure employer demand and posting age, not candidate supply. Hiring outlook (`Favourable` / `Competitive` / `Hard to fill`) is a demand-side estimate using configurable thresholds in `app/config.py`.
4. **Single data source & static FX rates:** Only Adzuna is queried, and cross-currency normalization uses fixed reference FX rates with an explicit `fx_rate_date` in `app/config.py`.
