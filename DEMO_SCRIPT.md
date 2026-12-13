# 2–3 Minute Demo Walkthrough Script

1. **Intro (0:00–0:20):**
   - Show the Obsidian Control Room UI (`http://127.0.0.1:8000`) and explain the core idea: *"Show me the proof — Python calculates every number with exact Adzuna posting IDs; the LLM only clarifies, searches, and writes verified prose."*

2. **Pause & Resume Demo — `"Engineer, Texas"` (0:20–1:15):**
   - Click the **`Engineer · Texas`** preset and hit **Launch Scout**.
   - Point out the **Flight Recorder** lighting up `intake -> check_clarity -> ask_user ⏸` live over SSE.
   - Show the **Clarify** card (2 questions + quick-choice chips), select `"Software"` + `"Austin"`, and click **Resume Scout** (same `thread_id`).
   - Show **Plan Approval** (`approve_plan ⏸`): edit/add a title chip or adjust lookback days, then click **Approve & Fetch Jobs**.

3. **Brief & "Show Me the Proof" (1:15–2:15):**
   - Once `verify_numbers` completes, highlight the **Hiring Outlook** badge, **Pay Range Bar** (noting predicted salaries excluded), **Offer Percentile Slider**, and **Skill Coverage** (`X of N postings`).
   - Hover a number/skill bar to show the **Evidence Lens** preview, then click to pin the **Proof Drawer** with real Adzuna postings and links.
   - Toggle **Light Export Theme** and click **Export .MD / .JSON**.

4. **Code & Edge Cases Tour (2:15–2:50):**
   - Briefly show `app/graph.py` (`StateGraph`, `Send`, `MemorySaver`, `SqliteStore`), `app/nodes/clarify.py` (pure `interrupt()`), and `app/analysis/salary.py` (`salary_is_predicted` exclusion + `< 5` guard).
   - Mention `pytest -v` (24 passing tests) and honest limitations in `README.md`.
