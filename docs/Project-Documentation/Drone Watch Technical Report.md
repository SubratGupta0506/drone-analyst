# Drone Watch: A Drone Security Analyst Agent Prototype
 
**Technical report. Author: Subrat**
 
---
 
## 1. Summary
 
This report explains what I built for the Drone Security Analyst Agent assignment, why I made each design choice, and what testing showed.
 
**Problem.** A property owner cannot watch camera feeds around the clock, so incidents are missed and reviewing footage by hand is slow.
 
**What I built.** Drone Watch is a prototype security analyst for one docked drone watching one property for one day. It reads simulated telemetry (time, location, altitude, position) and simulated frame descriptions (text). It logs what it sees, raises rule-based alerts, indexes every frame in SQLite and ChromaDB, and answers follow-up questions through a LangChain agent with a Groq LLM. A FastAPI server and a custom web page sit on top, hosted on a free Hugging Face Space.
 
**Headline results.**
 
1. On the sample day the system processed **50 frames** and raised **7 alerts** (**3 HIGH**, **2 MEDIUM**, **2 LOW**). Python rules decide every alert, never the LLM.
2. The test suite has **59 passed, 1 skipped** in the fast run and **9 passed** in the slow run. A deliberate rule change made a boundary test fail, and restoring it made the test pass.
3. At scale, **5,000 frames** were ingested in under one second (**0.70 s** and **0.97 s** in two runs), with a time query in about **2 to 3 ms** and an object query in about **10 to 12 ms**.
**Links.**
 
| Item | Link |
|-------------------------------|------------------------------------------------------|
| Live demo | https://subrat05-drone-watch.hf.space |
| GitHub repo (private, assignments@flytbase.com added) | https://github.com/SubratGupta0506/drone-analyst |
| Demo videos (V1 to V4) | https://drive.google.com/drive/folders/1x8XpD4bszd4WLtwAkLInNKuuhOrewu1I?usp=sharing |
 
---
 
## 2. Problem and approach
 
The problem is turning a stream of drone observations into alerts, a searchable memory and answers a property owner can use, so my approach splits the work into three requirements and gives each one its own component.
 
**R1. Real-time alerts.** The system processes each frame in time order and raises an alert at once when a rule is broken. There are three severity levels: HIGH, MEDIUM and LOW. If several rules match one frame, the highest severity is reported. Acceptance: a person at the Main Gate at 00:01 raises a HIGH alert, and the same scene at 12:00 raises none.
 
**R2. Searchable frame-by-frame memory.** Every frame is logged with timestamp, location, altitude, objects and description. It can be queried by time, object, location or meaning. Acceptance: "all truck events" and "00:00 to 01:00" return the correct frames, and "suspicious person" finds a loitering frame.
 
**R3. Pattern awareness and Q&A.** The agent detects repeats, summarizes the day in one sentence, and answers follow-up questions using what it saw earlier. Acceptance: "Did the blue truck enter twice?" gives the right answer with times.
 
My approach rests on one principle: use the cheapest reliable tool for each job. Exact questions (time, object, location) go to SQL. Questions about meaning go to a vector index. Alert decisions go to plain Python rules, because they must be predictable, testable and instant. The LLM is used only where language is the point: answering questions from retrieved records. The core pipeline, search and alerts work without the LLM.
 
Out of scope for this prototype: real drone control, live video streaming, face recognition, SMS or email delivery of alerts, and multi-drone coordination.
 
---
 
## 3. Assumptions, and the questions I would ask
 
The brief leaves several points open, so I list the questions I would ask FlytBase and the assumption I made in place of each answer.
 
| Unclear point | Assumption I made |
|-----------------------------|----------------------------------------------------------|
| How many drones and properties? | 1 drone, 1 property, 1 day of data |
| How fast must alerts arrive? | No target was given, so each frame is processed in time order and its alert is produced as soon as that frame is processed |
| What counts as loitering? | The same person in **3** frames within **15** minutes at a restricted location (R-B) |
| What hours are night? | **21:00 to 05:00**, start inclusive, end exclusive, configurable in `CONFIG` |
| What is the real alert channel (SMS, email)? | No delivery channel. Alerts are written to a log and shown in the web app |
| What produces the frame descriptions? | Simulated text frames stand in for a vision model |
 
Every threshold above lives in the `CONFIG` dictionary at the top of `src/alerts.py`, so changing an assumption is a one-line edit.
 
---
 
## 4. Architecture and design decisions
 
The architecture is a one-way pipeline from ingestion to two indexes and a rule engine, with the agent reading from all three, and I documented it in five diagrams.
 
**The five diagrams** (in `docs/architecture.md`, as images and as editable Mermaid sources):
 
1. **System architecture.** Telemetry and frame descriptions are validated and sorted by time, then pass through the object extractor. The extractor feeds the SQLite frame index, the ChromaDB semantic index and the alert rule engine. Six agent tools read from these and feed the LangChain agent, which feeds the FastAPI web app.
2. **Frame processing flow.** A frame is validated (bad frames are logged and skipped), objects are extracted, the frame is stored in SQLite and ChromaDB, rules run, the highest severity is kept with repeats muted for 10 minutes, and the context memory is updated.
3. **Alert rules.** Each of the six rules (R-A to R-F) is checked against every new frame. The highest severity wins, one alert per frame.
4. **SQLite data model.** Three tables: `frames`, `objects` and `alerts`. Keys are chosen so that re-running never duplicates rows.
5. **Agent and context flow.** The user question is combined with context memory and sent to the agent, which calls up to 5 rounds of tools. If Groq is unavailable or the session limit is reached, an offline keyword router answers instead.
**Design decisions.**
 
| Decision | Why | Alternative rejected |
|--------------------|------------------------------------|------------------------|
| Text-simulated frames | The assignment allows it. Stock video has no real telemetry, so any timestamps would be invented | Real video only (too risky for the time) |
| SQLite plus ChromaDB | SQLite for exact queries (time, object, location). ChromaDB for meaning-based search | One database only (cannot do both well) |
| SQLite is the source of truth | An `index_status` column lets a frame stay searchable if the ChromaDB write fails | Writing to both stores with no status |
| Rule-based alerts | Predictable, testable and instant | LLM decides alerts (slow, inconsistent) |
| Groq LLM only for the agent | Free and fast. The pipeline works without it, and the agent falls back to a keyword router | Local model (large download) |
| Six small agent tools | A few well-described tools keep routing simple and answers grounded in records | A larger multi-step agent |
| FastAPI plus a custom front end | Matches the Drone Watch design and reuses the tested modules unchanged | Streamlit (could not match the design) |
| R-F counts night-hour visits per day | My own design choice: a person at 00:01 and again at 21:00 is a returning person | Per-night sessions (built first, then replaced) |
| R-E needs a known color or make | Two trucks with no color or make could be different vehicles, so no repeat is claimed | Matching on vehicle type alone (gave a false repeat alert) |
| Hugging Face ZeroGPU Space | Free hosting for a public link | Docker Space (paid), laptop with a tunnel (link dies when the laptop sleeps) |
 
**Validating the design with other AI tools.** Before building further I asked Gemini and ChatGPT to critique my first architecture. I accepted six points: SQLite as the source of truth with `index_status`, exact filters in SQL and meaning in ChromaDB, a sliding window for loitering, one alert per frame with deduplication, the LLM never deciding alerts, and an optional agent. I rejected a rewrite to a single DuckDB database (too large for the time, listed as future work), the SQLite write-lock concern (one drone and one day means no concurrent writers), dropping LangChain (the assignment names it), LLM extraction latency (extraction is plain Python) and Streamlit rerun friction (avoided by using FastAPI).
 
**Future work: BLIP rather than CLIP.** If I replaced the simulated text with a real vision model, I would choose BLIP over CLIP. BLIP writes captions, so its output is a sentence that drops straight into the existing pipeline in place of the simulated description. CLIP only matches an image against labels I supply, so it cannot describe a scene I did not anticipate. I have not built or tested this. It is future work, and the pipeline after the text source would not need to change.
 
---
 
## 5. Implementation
 
The implementation is a Python pipeline of small modules, each with one job, and I describe them in the order a frame flows through the system.
 
### 5.1 Pipeline
 
`src/pipeline.py` loads `data/sample_data.json`: **50** simulated frames covering one day across **6** locations. Each frame carries time, location, altitude, position and a text description. The loader validates every entry, drops duplicate frame IDs, and sorts by time. Invalid entries (missing time, bad time, empty description) are skipped with a warning while valid rows are kept.
 
A plain-Python extractor finds the person, vehicle, color, make and activity in each description. I used no LLM here, so there is no latency and no hallucination inside the data pipeline. It writes log lines such as `Blue Ford F150 parked at Garage, 12:00.`
 
### 5.2 Alert rules
 
`src/alerts.py` holds the rule engine. It keeps state (sliding windows, vehicle sightings, visit tracking and the last time each rule fired) and is called once per frame in time order.
 
| Rule | Severity | Fires when |
|------|---------|--------------------------------------------------------|
| R-A | HIGH | A person is at the Main Gate during night hours (21:00 to 05:00) |
| R-F | HIGH | A person returns to the Main Gate: 2 or more separate night-hour visits in the day |
| R-D | HIGH | The gate is described as open during night hours |
| R-B | MEDIUM | A person appears in 3 frames within 15 minutes at a restricted location |
| R-C | MEDIUM | An unknown vehicle appears at night |
| R-E | LOW | The same vehicle (known color or make) is seen again |
 
Restricted locations are Main Gate, Back Perimeter and Warehouse. One alert is raised per frame, at the highest severity, with ties broken by a fixed rule priority. The same rule at the same location is muted for **10** minutes. For R-F, a new visit starts when the person was absent for at least 30 minutes (`return_gap_minutes`).
 
### 5.3 SQLite and ChromaDB indexing
 
`src/database.py` stores three tables. `frames` holds the frame and its `index_status`. `objects` has primary key `(frame_id, obj_index)`, so one frame can hold several objects of the same type. `alerts` has primary key `(frame_id, rule)`, so re-running never duplicates an alert. SQLite answers exact queries by time, object and location.
 
`src/semantic_index.py` stores one embedding per frame in ChromaDB, using the `all-MiniLM-L6-v2` model, with day and night tagging. The frame ID is the Chroma ID. SQLite stays the source of truth, so a failed Chroma write does not make a frame unsearchable.
 
### 5.4 Agent and context memory
 
`src/agent.py` is a LangChain agent using a Groq LLM with six tools: `search_by_object`, `search_by_time`, `search_by_meaning`, `get_alerts`, `vehicle_report` and `summarize_day`. It may make up to 5 tool-call rounds per question.
 
`src/context.py` builds the context memory: day facts, alerts, the last 6 turns verbatim, and older turns summarized. If Groq fails or the session limit is reached, an offline keyword router answers from the same tools, and every offline answer ends with a recommendation. The LLM never decides alerts. It only answers from retrieved records.
 
### 5.5 Web app and deployment
 
The web app is a FastAPI server (`app.py`) with a custom web page. It reuses the tested modules unchanged. It is hosted on a free Hugging Face ZeroGPU Space. The Space expects a Gradio app, so a hidden Gradio app with a marker function satisfies ZeroGPU's startup check, while the real app runs on CPU. A session limit of **15** online questions protects the free Groq API key. Frame descriptions are labelled as simulated throughout, including in the web app.
 
---
 
## 6. Results
 
The results below come from running the sample day, and each one has a pointer to the matching demo video and a screenshot.
 
### 6.1 Logs and alerts (see Video 1, Processing and alerts)
 
On the sample day the system processed **50** frames and raised **7** alerts: **3** HIGH, **2** MEDIUM and **2** LOW. The index check at the end of the run shows 50 rows in `frames`, 17 in `objects`, 7 in `alerts`, 50 frames in ChromaDB and 0 frames pending.
 
Example log line: `Blue Ford F150 parked at Garage, 12:00.`
 
Example alert: `Person loitering at Main Gate, 00:01.`
 
The 00:01 person frame is the acceptance case for R1: HIGH at night, with the same scene at midday raising none.
 
![Figure 1. End of the `python src/main.py` run: the last alerts, the summary of 50 frames and 7 alerts, and the index check.](report_images/fig1_main_output.png){width=4.9in}
 
### 6.2 Search (see Video 2, Indexing and search)
 
An exact object search for "truck" returns **4** frames: 12:00 (the Blue Ford F150 at the Garage), 12:45 (a box truck at the Warehouse), 15:55 (a utility pickup truck passing the Garage) and 17:30 (the Blue F150 returning to the Garage).
 
![Figure 2. Exact filter in the web app: object "truck" returns four frames.](report_images/fig2_truck_search.png){width=4.9in}
 
A semantic search for "suspicious person" returns this top 5: 00:06, 02:30, 00:11, 21:00 and 20:59. The app tags each result NIGHT or DAY, so the 20:59 frame is tagged DAY and 21:00 is tagged NIGHT, which matches the 21:00 night start. The 00:01 frame ranks just outside the top 5 because its text says "standing", not "pacing". I kept this as a documented finding instead of tuning it away.
 
![Figure 3. Search by meaning: "suspicious person" returns the top 5 frames with day or night tags.](report_images/fig3_semantic_search.png){width=4.9in}
 
### 6.3 Agent (see Video 3, Agent)
 
For the question "What vehicles came today?" the agent reports **10 sightings across 7 vehicles**, with times for each, and ends with a Recommendation line. It lists the Blue Ford F150 at 12:00 and 17:30, the silver car at 08:00 and 17:45, and the unidentified car (19:15) and truck (12:45, 15:55) as vehicles with no known color. Its recommendation is to flag those two for follow-up and to cross-check the 02:30 white car against the 02:30 MEDIUM alert.
 
One finding from the live agent: it defined night as 18:00 to 06:00 on its own. I fixed this by giving it the configured night hours and by making `search_by_time` handle windows that cross midnight.
 
![Figure 4. Agent answer to "What vehicles came today?" with the vehicle list and a Recommendation.](report_images/fig4_agent_answer.png){width=4.9in}
 
### 6.4 Day summary
 
The day summary is one sentence, built in plain Python from the data:
 
> "50 frames processed, 10 vehicle sightings, 7 alerts (3 HIGH, 2 MEDIUM, 2 LOW); all 3 HIGH alerts came at night, at Main Gate (00:01, 21:00, 23:15)."
 
The "Run the day" button in the web app produces this summary and the alert log below it, including the R-F alert for the returning person and the R-D alert for the open gate at 23:15.
 
![Figure 5. Day summary and alert log in the web app.](report_images/fig5_day_summary.png){width=4.9in}
 
### 6.5 Scale (see Video 4, Testing and scale)
 
I measured scale twice on the development laptop (Windows, Python 3.13). The numbers differ between runs, so I show both.
 
| Test | Frames | Documented run | Latest run (Figure 6) |
|--------------------------|--------|------------------------------|------------------------------|
| Pipeline, alert engine, SQLite | **5,000** | ingestion **0.70 s**, **540** alerts, `by_time` **2.1 ms**, `by_object` **11.9 ms** | ingestion **0.97 s**, **540** alerts, `by_time` **2.8 ms**, `by_object` **9.9 ms** |
| Embedding and ChromaDB | **500** | indexing **27.93 s**, one query **38.7 ms** | indexing **41.69 s**, one query **85.5 ms** |
 
Semantic indexing is by far the slowest step because each frame is embedded one at a time. Batching the embeddings is the obvious speed-up. Timing depends on the machine and its load, which is why the two runs differ. The alert count (540) is the same in both runs.
 
![Figure 6. Scale tests (`pytest -v -s -k T19`): 5,000 frames through the pipeline and database, and 500 frames through the semantic index.](report_images/fig7_scale_test.png){width=4.9in}
 
---
 
## 7. Testing and validation
 
My testing strategy is unit tests per component, a fake LLM so the suite runs offline, a scale test, and one experiment to prove the tests can fail.
 
**Strategy.** There are unit tests for the pipeline, alert rules, SQLite index and semantic index. A small class stands in for the Groq model and walks through the real tool-calling loop, so no network or API key is needed. Database tests use in-memory SQLite, semantic tests use pytest's temporary folders, and no test touches the real `data/drone.db` except read-only agent tests. Night-dependent rules read their hours from `CONFIG` instead of hardcoding them.
 
**Counts.**
 
| Run | Result |
|---------------------------------|----------------------------------------------------------|
| Fast (`pytest -v -m "not slow"`) | **59 passed**, 1 skipped (live Groq test), 9 deselected, 105.72 s |
| Slow (`pytest -v -s -m slow`) | **9 passed**, about 77.33 s |
 
The skipped test only runs with a real key and `RUN_LIVE_TESTS=1`. The full test table is in `docs/testing.md`.
 
![Figure 7. Fast test run: 59 passed, 1 skipped, 9 deselected in 105.72 s.](report_images/fig6_pytest_fast.png){width=4.9in}
 
**Dynamic inputs and emergencies.** Frames can arrive one at a time, so several tests feed the engine and the databases at runtime. `test_t14_runtime_alert` checks that a new frame is alerted immediately. `test_t15_dedupe_multiple_rules` builds several HIGH situations and checks that all are raised and none is hidden by the dedupe window. The dedupe regression test shows the same rule is muted for 10 minutes and fires again afterwards.
 
**The deliberate-break experiment.** To check that the tests can fail, I changed `night_start` in `src/alerts.py` from 21:00 to 22:00 and re-ran the suite. `test_t16_night_boundary` failed, because the 21:00 boundary frame no longer counted as night. I restored the file with `git checkout src/alerts.py` and the suite passed again. This shows the boundary test depends on the configured night hours and does not pass by accident.
 
**The test I wrote myself.** Most tests were drafted with AI help. One I wrote myself: `test_loitering_at_warehouse_fires_but_not_at_garage`. It checks that 3 person frames within 15 minutes at the Warehouse raise R-B, while the same pattern at the Garage (not a restricted location) raises nothing. It passed.
 
---
 
## 8. What went wrong and what I learned
 
Testing and running the system found nine problems that my first design and the AI critiques did not, so the table below lists each with how I found it and what I did.
 
| # | Issue | How found | Fix |
|---|---------------------------|-------------------------|-------------------------------|
| 1 | Dedupe boundary used `<` instead of `<=`, so a rule at exactly 10 minutes re-alerted at 00:11 | Reading the alert list for 00:00 to 01:00 | Changed to `<=`. Covered by `test_dedupe_regression` |
| 2 | Objects key `(frame_id, type)` collapsed two same-type objects, then crashed on insert | The first 5,000-frame scale test raised `IntegrityError` | Key is now `(frame_id, obj_index)`. Covered by two tests, including a schema-migration test |
| 3 | Stale alerts stayed in the database after a rule change | Context output listed an alert that `main.py` no longer printed | `main.py` clears alerts and objects at the start of each run |
| 4 | Returning-person rule paired visits from different nights | Checking time logic around midnight | Redesigned: R-F counts night-hour visits per day, by design. Five `test_rf_...` tests |
| 5 | False repeat-visitor alert for two different trucks with no color or make | Reviewing alert output | R-E now needs a known color or make. Covered by `test_unidentified_vehicles_do_not_trigger_repeat_visitor` |
| 6 | Midnight-crossing time search returned nothing. My first fix briefly accepted invalid times | A failing run, then an existing test caught the second error | Search now wraps midnight and still rejects invalid times. Covered by `test_tool_search_by_time_wraps_midnight` |
| 7 | Semantic search ranked the "standing" frame below the "pacing" frames | The first version of the semantic test failed | Test now checks the loitering event is surfaced and a night frame ranks first. Kept as a documented finding |
| 8 | Windows file locking made temporary Chroma folders fail to delete | A failing semantic test | Tests use pytest's `tmp_path` and release the index before cleanup |
| 9 | Docker Spaces are paid | Setting up deployment | Switched to a ZeroGPU Gradio Space |
 
I also found the online agent choosing its own definition of night (18:00 to 06:00), described in section 6.3.
 
**What surprised me.** I expected the hard part to be the LLM, and it was the opposite: the bugs were in time handling and keys, in code that looked correct. Midnight was the worst offender and caused three separate problems (items 4, 6 and the night-hours agent finding). The scale test found a crash that small tests never would have, because only a large run produced two same-type objects in one frame. My own rule design (R-F) changed after I tested it, which taught me that a rule that reads well can still pair the wrong events. I also learned that an LLM will fill a gap in its instructions with its own assumption, so the system must hand it the configured facts instead of trusting it to guess them.
 
---
 
## 9. Where AI helped, and where I stepped in
 
I used four AI tools for different jobs, and I checked everything they produced by running it. The log of each session is in `NOTES.md`.
 
| Tool | Used for | What I changed myself |
|------------|--------------------------|----------------------------------------------------|
| Claude (claude.ai) | Action plan for all phases, feature spec draft, architecture, reviewing code and test failures, documentation | In the spec I set night to 21:00 to 05:00, loitering to 3 frames in 15 minutes, added HIGH, MEDIUM and LOW severity to R1, and added multi-drone to out of scope. For R-F, Claude suggested a per-night-session fix. I replaced it with my own per-day rule, rewrote the alert message to list every visit time, and added tests for same-night, across-midnight, single-visit, daytime and other-location cases |
| Claude Code | First drafts of `models.py`, `pipeline.py`, `alerts.py`, `semantic_index.py`, and with ChatGPT the agent files (`tools.py`, `context.py`, `agent.py`, `chat.py`) and the tests | Fixed 4 bugs in the extractor (see below). Added my own rule R-F with a 30-minute gap. Checked the output on `sample_data.json` and `bad_data.json` and at the boundary times 20:59, 21:00, 04:59 and 05:00. Ran 5 pass checks on the semantic index and compared a plain index with a day/night tagged one on 3 queries. Tested tool queries, follow-up context, no-match handling and the offline fallback against SQLite and Chroma |
| Gemini | Generated `sample_data.json` (50 frames), architecture critique | Accepted 6 critique points and rejected the DuckDB rewrite and the SQLite lock concern. Hand-wrote `bad_data.json`: invalid times (25:99, 25:101, 90:00), a missing time field, an empty description, a shortened location ("Gar") and an altitude changed from 20 m to 0 m, to test validation |
| ChatGPT | Architecture critique, debugging a path error in `check_data.py`, UI mockups, and the agent files together with Claude Code | Applied the path fix (using `__file__`), then ran and verified the agent behavior myself as listed above. My log records the sample data and the path fix under both Gemini and ChatGPT |
 
Across the tools, the changes I made myself include the R-F returning-person design, the dedupe fix, the `bad_data.json` invalid-entry file and the Warehouse versus Garage test.
 
**Where AI output was wrong or did not fit.** Claude Code's first extractor had four bugs: it missed some vehicles, double-counted "F150 pickup truck", gave wrong colors in scenes with several vehicles, and read "parked" as a person's activity. I fixed all four. Claude's per-night-session design for R-F did not match what I wanted, because a person at 00:01 and again at 21:00 should count as a return, so I replaced it. The Gemini critique proposed a DuckDB rewrite and warned about SQLite write locks. Both were wrong for a one-drone, one-day prototype, and I rejected them with reasons (section 4). Neither critique predicted any of the bugs in section 8. Those came from running and testing the code. The online LLM agent invented its own night hours. My log does not record which tool produced each of the nine bugs, so I do not attribute them.
 
---
 
## 10. Limitations and what I would do with more time
 
The main limitation is that the system reasons over simulated text, so none of its detection accuracy has been measured on real video.
 
**Limitations.**
 
| Limitation | Detail |
|----------------------|-----------------------------------------------------------|
| Simulated input | Frame descriptions are text, not vision-model output |
| Assumed definitions | Night (21:00 to 05:00) and loitering (3 frames in 15 minutes) are assumptions, both configurable |
| Vehicle identity | Repeat-vehicle identity needs color or make. Without them, R-E claims no repeat |
| Vehicle report grouping | In the agent answer, the two trucks with no known color (12:45, 15:55) appear as one entry, although R-E does not treat them as a repeat. The agent recommends confirming their identity |
| Extractor coverage | The extractor finds at most one match per vehicle phrase |
| R-F scope | R-F counts night-hour visits across one day. Multi-day data would need real dates |
| LLM wording untested | Agent answer wording is not validated, because the LLM is mocked in tests |
| Embedding speed | Embedding is sequential and slow (500 frames took **27.93 s** and **41.69 s** in two runs) |
| Semantic ranking | The embedding model reads wording, so "standing" ranks below "pacing" for "suspicious person" |
| Model dependence | The semantic test depends on `all-MiniLM-L6-v2`, and its ranking could change with another model |
 
**With more time I would:**
 
| Next step | Purpose |
|-----------------------------------------|----------------------------------------|
| Run BLIP captions on OpenCV frames and feed them into the same pipeline | Replace simulated text with real vision output |
| Batch the embeddings | Cut indexing time |
| Add object tracking | Identify the same vehicle or person across frames |
| Add video-level summarization | Go beyond a summary built from counts |
| Add real alert delivery (SMS or email) | Make alerts reach a person |
| Add multi-day data and multi-drone support | Remove the one-drone, one-day assumption |
 
---
 
## 11. Learning notes
 
This section records which tools were new to me, so the reader can judge how much I learned during the build.
 
ChromaDB and Hugging Face Spaces were new to me. I had used LangChain before this project.
 
Both new tools taught me something specific. With ChromaDB I learned that a vector index ranks by wording: "standing" ranked below "pacing" for "suspicious person", so exact filters stay in SQL. I also hit Windows file locking with Chroma's temporary folders and fixed it in the test setup. With Spaces I ran into the paid-Docker limit and worked around it with a ZeroGPU Gradio Space and a hidden marker app that satisfies the startup check while the real app runs on CPU.
 
---
 
## Appendix: repo structure and how to run
 
### Repo structure
 
```
drone-analyst/
├── data/
│   ├── sample_data.json      # 50 simulated frames covering one day
│   └── bad_data.json         # deliberately invalid entries for error-handling tests
├── src/
│   ├── models.py             # Frame, DetectedObject, Alert dataclasses
│   ├── pipeline.py           # load and validate frames, extract objects, log lines
│   ├── alerts.py             # rule engine (R-A to R-F) with a CONFIG dict
│   ├── database.py           # SQLite frame index and queries
│   ├── semantic_index.py     # ChromaDB semantic search
│   ├── tools.py              # six plain-Python tools used by the agent
│   ├── context.py            # context memory
│   ├── agent.py              # LangChain + Groq agent with offline fallback
│   ├── chat.py               # command-line chat
│   ├── main.py               # runs the whole pipeline
│   └── demo_queries.py       # read-only demo queries
├── tests/                    # pytest suite
├── docs/                     # feature spec, architecture, testing, report
├── NOTES.md                  # log of AI tool use
└── requirements.txt
```
 
### How to run
 
Tested on Windows 11 with Python 3.13. Python 3.10 or newer should work.
 
```bash
git clone https://github.com/SubratGupta0506/drone-analyst
cd drone-analyst
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Mac / Linux
pip install -r requirements.txt  # first install takes a few minutes: PyTorch is large
```
 
The online agent needs a free Groq key. Copy `.env.example` to `.env` and set `GROQ_API_KEY` and `GROQ_MODEL`. Everything else works without a key, and the agent answers in offline mode. The first run downloads the `all-MiniLM-L6-v2` model (about 90 MB).
 
```bash
python src/main.py               # process the day: logs, alerts, SQLite and Chroma indexes
python src/demo_queries.py       # read-only demo queries
python src/context.py            # context memory demo
python src/chat.py               # chat with the agent (Groq)
python src/chat.py --offline     # chat with the offline keyword router
 
pytest -v -m "not slow"          # fast tests
pytest -v -s -m slow             # embedding and scale tests
 
pip install fastapi "uvicorn[standard]"
python app.py                    # web app at http://127.0.0.1:7860
```
 
`main.py` rebuilds `data/drone.db` and the Chroma index at the start of every run, so results are repeatable.
 