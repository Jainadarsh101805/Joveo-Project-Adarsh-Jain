# Talent Market Scout — Technical Write-Up

## 1. Architecture
The agent is built as an explicit LangGraph `StateGraph` (`app/graph.py`) backed by a typed `AgentState` (`app/state.py`). A core design boundary separates **language judgement** from **numerical computation**:
- **LLM responsibilities:** evaluating request clarity (`check_clarity`), drafting title variants (`plan_search`), deciding `search_jobs` tool calls (`fetch_agent`), summarizing qualitative batch themes (`analyse_batch`), and writing narrative prose (`write_brief`, with `gemini-3.5-flash` primary + `gemini-3.5-flash-lite` fallback).
- **Deterministic code responsibilities:** deduplication and title-relevance filtering (`clean_dedupe`), annualizing and filtering pay (`app/analysis/salary.py`), alias-merged skill extraction grounded strictly in posting text (`app/analysis/skills.py`), confidence and demand-side outlook (`app/analysis/confidence.py`, `app/analysis/outlook.py`), and numeric verification (`verify_numbers`).

When more than 200 cleaned postings are gathered, `route_after_clean_or_fanout` uses LangGraph's `Send` API to fan out `analyse_batch` in parallel across 200-posting chunks and merges results by `posting_id` in `merge_stats`. Every metric retains its supporting `posting_ids` so the UI and JSON export can prove every number.

## 2. Human-in-the-Loop & Memory
Two explicit `interrupt()` checkpoints pause execution on `MemorySaver` and resume on the same `thread_id` via `Command(resume=...)`:
1. **`ask_user`** (after `check_clarity`): triggers only when role or location is ambiguous (e.g., `"Engineer, Texas"`), asking at most 3 questions with quick-choice chips. Clarification is capped at 2 rounds; if answers remain vague (e.g., `"anything"`), `check_clarity` records explicit assumptions and proceeds.
2. **`approve_plan`** (after `plan_search`): lets the user edit title variants, lookback days, and target count before spending API quota.

Both pause nodes contain **only** `interrupt()` before applying user input, because LangGraph restarts a node from the top on resume—keeping LLM and API calls in separate nodes prevents duplicate calls. Long-term preferences (such as currency) persist across runs via a SQLite-backed LangGraph `BaseStore` (`app/store.py`).

## 3. Failure Modes (What Can Go Wrong & Why)
- **Snippet truncation:** Adzuna returns partial descriptions, so required skills mentioned later in a full JD are missed. We mitigate this by reporting `"skills visible in X of N postings"` rather than claiming 100% coverage.
- **Sparse or predicted pay:** Many listings have no salary or `salary_is_predicted = 1`. Excluding predicted pay can leave `< 5` disclosed postings; in that case, the agent refuses to render a salary band rather than fabricating one.
- **Prompt injection in job text:** Job descriptions are untrusted third-party text. Prompts explicitly instruct the LLM to treat postings strictly as data, and `verify_numbers` rejects any number in prose not found in `stats` (retrying once, then falling back to a deterministic template).
- **Demand-only outlook:** Postings reflect open requisitions, not applicant supply. Thresholds in `app/config.py` are tuned as demand-side heuristics and documented transparently.

## 4. What's Next
With more time, I would add: (1) a second jobs source (e.g., Greenhouse/Lever public boards) to reduce single-source bias, (2) a Postgres checkpointer and Store for multi-worker production deployment, (3) live FX rate fetching, and (4) supply-side talent density signals to calibrate the hiring outlook.
