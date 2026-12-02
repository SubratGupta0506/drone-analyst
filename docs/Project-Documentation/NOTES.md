# AI Usage Log
 
This is a running log of every AI session on this project: which tool, what I asked, what it produced, and what I changed or decided myself. I used several tools on purpose, partly because of free-tier limits, and I checked and ran everything the AI gave me.
 
## Tool usage and limits
 
| Tool | Plan | How I used it | Limits I hit and how I handled them |
|---|---|---|---|
| Claude Code | Used heavily; about 49M tokens in total (my own count) | First drafts of the pipeline, alerts, database, semantic index, agent modules and the pytest suite | Slow on very large single prompts (one run had to be stopped after about 45 minutes), and its auto mode sometimes timed out on shell commands. I stopped the run, ran commands in my own terminal, and moved the remaining work to other tools |
| Claude.ai | Free plan | Planning, architecture, code review and fixes, debugging, documentation, the web app and deployment | Hit the free limit 6 times. Each time I started a fresh chat with the action plan and a short status, and continued the same day |
| ChatGPT | Go plan | Architecture critique, debugging help, UI mockups, report drafting, and a standing "debugger" chat | Used as the second tool when Claude was rate-limited |
| Gemini | Pro plan | Generating `sample_data.json`, independent architecture critique | Used for long generated files |
 
How I managed the limits: one phase per chat, a saved action plan (`docs/ACTION_PLAN.md`) pasted at the start of each new chat, complete files per request, and running every command myself and pasting back the real output. AI answers that were only predictions were not accepted until I ran the code (for example, the R-B loitering check).
 
## Log
 
| Date | Tool | What I asked | What AI produced | What I changed |
|------|------|--------------|------------------|----------------|
| 1 Dec | Claude.ai | Action plan | Plan for all phases | Saved to docs/ |
| 1 Dec | Claude.ai | Feature spec | Draft spec with value, 3 requirements, assumptions | Changed night hours to 21:00-05:00, loitering to 3 frames in 15 min, added HIGH/MEDIUM/LOW severity to R1, added multi-drone to out of scope |
| 1 Dec | Gemini + ChatGPT | Architecture critique | 8-point critiques from each | Accepted 6 points (index_status, SQL vs vector split, sliding window, highest severity, LLM not deciding alerts, optional agent); rejected DuckDB rewrite and SQLite lock concern |
| 1 Dec | Gemini + ChatGPT | Generated sample_data.json; debugged check_data.py path error | 50-frame JSON; path fix using __file__ | Hand-wrote bad_data.json with invalid timestamps (25:99, 25:101, 90:00), missing time field, empty description, shortened location ("Garage" to "Gar"), and altitude changed from 20m to 0m to test validation |
| 1 Dec | Claude Code | Phase 5 core: models.py, pipeline.py, alerts.py (rule engine with CONFIG dict, sliding windows, dedupe, highest severity per frame) | 3 dataclasses; JSON loader with validation; object extraction (people, vehicles, colors, makes, activities); log formatting; AlertEngine with rules R-A to R-E and a midnight-aware night check | Fixed 4 bugs in the extractor (missed vehicles, double-counted "F150 pickup truck", wrong colors in mixed scenes, person activity picking up "parked"). Added my own rule R-F (returning intruder at Main Gate at night, HIGH, 30 min gap). Verified on sample_data.json (50 frames) and bad_data.json (3 bad frames skipped with warnings), plus the boundary checks (20:59 / 21:00 / 04:59 / 05:00) |
| 1 Dec | Claude Code | Phase 6 Step 2: src/semantic_index.py with ChromaDB and sentence-transformers | SemanticIndex class with daypart_tag option ([night]/[day] prefix), build_text(), add_frame() with upsert, count(), semantic_search(); two indexes (plain vs tagged) with side-by-side comparison for 3 queries | All 5 PASS checks: both indexes have 50 frames, re-run idempotent, night query returns night frame in top-3, garage query returns Garage frame, empty query returns empty list. DAYPART_TAG=True (tagged 4/5 night frames vs plain 3/5) |
| 1 Dec | Claude Code | Phase 6: SQLite index (database.py), main.py wiring, demo_queries.py, alert persistence | FrameDB with frames, objects and alerts tables, index_status, queries by time, object and location; main.py that indexes into SQLite and ChromaDB; demo queries | Ran the 12 verification checks myself. Found and fixed the dedupe boundary (`<` re-alerted at 00:11, now `<=`), the objects key that collapsed same-type rows, and the demo writing to the real database (now `data/demo.db`) |
| 1 Dec | Claude.ai | Review of Phase 5 and 6 output | Review notes and fixes | Ran `findstr` and the checks myself when an AI answer was only a prediction. Confirmed R-B fires at 00:11. Found that a "returning intruder" alert paired 00:01 and 21:00 (different nights) and chose a fix |
| 1 Dec | Claude Code | Phase 8: tools.py, context.py, agent.py (LangChain + Groq with tool calling), chat.py | Six plain-Python tools; context memory; Groq agent with an offline keyword-router fallback; command-line chat | Ran each step in my own terminal and matched the expected output. Used Groq only (no Ollama). Found a stale R-F alert left in `data/drone.db` and had main.py clear alerts and objects on every run |
| 1 Dec | Claude.ai | Context memory review | Fixes to vehicle naming (color, make, type), alert ordering (HIGH first), and `build_from_db` | Applied them and re-ran `python src/context.py` to check the output |
| 2 Dec | Claude Code | Phase 9: pytest suite (T1 to T19), conftest, testing doc draft | Test files for pipeline, alerts, database, semantic index and agent, using a fake LLM | Stopped the run when it took too long and finished by hand. Ran every suite myself. The first scale test crashed on two same-type objects in one frame (a real bug in the database key) |
| 2 Dec | Claude.ai | Fix failing tests and the database key | New `database.py` (key is frame_id + obj_index, with an automatic migration), rewritten semantic, database and agent tests, a 5,000-frame scale test | Fixed the alerts file mix-up between test files. Decided the R-F design myself (option A: night-hour visits per day) and had `alerts.py` rewritten to match. Recorded the T11 finding instead of weakening the test |
| 2 Dec | Me | Deliberate-break check and my own test | None (done by hand) | Changed `night_start` from 21:00 to 22:00, saw the boundary test fail, restored with `git checkout`. Wrote one test myself: Warehouse loitering fires R-B, Garage does not |
| 2 Dec | Claude.ai | README, testing.md, .env.example, .gitignore, architecture.md | Documentation files using my real numbers | Edited counts and names to match my runs (test counts, alert counts, scale numbers) |
| 2 Dec | ChatGPT | UI mockups (3 versions) from a prompt written with Claude | Pixel-style dashboard concepts inspired by the style of the FlytBase page but not copied | Chose version 3. Asked for a different identity from the reference (blueprint paper, navy and teal, orange accent, vertical tab rail, drone dock scene) |
| 2 Dec | Claude.ai | Web app: FastAPI server, custom HTML/CSS/JS page, Dockerfile | `server.py`, `web/index.html`, `requirements-web.txt`, `Dockerfile` | Ran it locally and checked every tab with screenshots. Replaced fake numbers from the mockup with real values from my data. Chose to move from Streamlit to a custom front end to match the design |
| 2 Dec | Claude.ai | Fixes found while running the app | Summary sentence rewritten from real data, no false repeat-visitor alert for two colorless trucks, night search across midnight, clearer search results | Ran the tests after each change. One of the fixes briefly let invalid times through; an existing test caught it, and I fixed it. Found that the online agent chose its own definition of night (18:00 to 06:00) and had it given the configured hours |
| 2 Dec | Claude.ai (with web search) | Free hosting after finding Docker Spaces are paid | A Gradio Space entry point (`app.py`) for Hugging Face ZeroGPU with a marker function, then a hidden Gradio app mounted on the FastAPI app after the first attempt failed | Created the Space, secrets and token myself, pushed to both remotes, and read the logs. Result: live demo at https://subrat05-drone-watch.hf.space |
| 2 Dec | ChatGPT | Standing debugger chat for deployment problems | Debugging help | Pasted exact errors and files, and applied only small changes |
| 2 Dec | ChatGPT | Five diagram images (architecture, frame flow, alert rules, data model, agent flow) | Image files | Checked labels against my code and fixed misspellings |
| 2 Dec | Claude.ai | Report prompt and facts sheet; video scripts | A prompt for drafting the report and four scripts | Filled the facts sheet with my own numbers, recorded the videos myself with my own voice |
 
## What I changed myself, in short
 
- Feature spec numbers and severity levels, and the R-F "returning person" rule and its final design
- The invalid test data in `bad_data.json`
- The decision to run commands in my own terminal and distrust AI answers that were predictions
- The deliberate-break test and one test written by hand
- The choice of UI direction and the move from Streamlit to FastAPI
- Hosting decisions (Docker, ZeroGPU) and all deployment steps
 