---
title: Drone Watch
emoji: 🚁
sdk: gradio
app_file: app.py
---
# Drone Security Analyst Agent
 
A prototype of an AI security analyst for a docked drone that watches a fixed property every day. It reads simulated telemetry and frame descriptions, logs what it sees, raises rule-based alerts, indexes every frame so it can be searched later, and answers follow-up questions through an LLM agent.
 
> **Live demo:** https://subrat05-drone-watch.hf.space

> **Demo videos:** https://drive.google.com/drive/folders/1x8XpD4bszd4WLtwAkLInNKuuhOrewu1I?usp=sharing 

> **Report (PDF):** https://drive.google.com/drive/folders/15JExebyGWrMXJKoqRhCjjDp5yg6-sO1G?usp=sharing
 
**Important:** Frame descriptions in this prototype are **simulated text**, not output from a vision model. The assignment allows this. The system reasons over those descriptions, and a real vision model could replace the text source without changing the downstream pipeline. I also built a separate experimental [Drone Video Lab](https://github.com/SubratGupta0506/drone-video-lab) using OpenCV and BLIP to generate captions from real video frames. It is not yet integrated into Drone Watch; see [Future work](#future-work).
 
---
 
## What it does
 
| Capability | How |
|---|---|
| Process telemetry and frames | `src/pipeline.py` loads `data/sample_data.json` (time, location, altitude, position, description), validates every entry, sorts by time |
| Identify objects and log them | Plain-Python extractor finds people, vehicles, colors, make (Ford F150) and activity, then writes log lines such as `Blue Ford F150 parked at Garage, 12:00.` |
| Real-time alerts | `src/alerts.py` rule engine (R-A to R-F). Python rules decide every alert, never the LLM |
| Frame-by-frame index | SQLite (`src/database.py`) for exact queries by time, object and location |
| Search by meaning | ChromaDB + sentence-transformers (`src/semantic_index.py`), for example "suspicious person" |
| Agent and follow-up questions | LangChain + Groq (`src/agent.py`) with six tools and context memory; works offline with a keyword router if the API is unavailable |
| One-sentence day summary | `summarize_day()` in `src/tools.py` (built in plain Python from the data) |
 
---
 
## Architecture
 
```mermaid
flowchart LR
  A[Telemetry: time, location, altitude] --> C[Ingestion and sync by timestamp]
  B[Frame descriptions: text now, VLM captions later] --> C
  C --> D[Object and event extractor]
  D --> E[(SQLite frame index)]
  D --> F[(ChromaDB semantic index)]
  D --> G[Alert rule engine]
  G --> H[Alert log and console output]
  E --> I[LangChain agent with Groq LLM]
  F --> I
  H --> I
  I --> J[Answers, recommendations, daily summary]
```
 
More diagrams (frame flow, alert rule flow, data model) are in [`docs/Project-Documentation/architecture.md`](docs/Project-Documentation/architecture.md).
 
### Alert rules
 
| Rule | Severity | Fires when |
|---|---|---|
| R-A | HIGH | A person is at the Main Gate during night hours (21:00 to 05:00) |
| R-F | HIGH | A person returns to the Main Gate: 2 or more separate night-hour visits in the day |
| R-D | HIGH | The gate is described as open during night hours |
| R-B | MEDIUM | A person appears in 3 or more frames within 15 minutes at a restricted location |
| R-C | MEDIUM | An unknown vehicle appears at night |
| R-E | LOW | The same vehicle is seen a second time (repeat visitor) |
 
One alert is raised per frame, at the highest severity. The same rule at the same location is muted for 10 minutes. All thresholds are in the `CONFIG` dictionary at the top of `src/alerts.py`.
 
---
 
## Setup
 
Tested on **Windows 11 with Python 3.13**. Python 3.10 or newer should work.
 
```bash
# 1. Clone and enter the project
git clone <your-repo-url>
cd drone-analyst
 
# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate            # Windows
# source venv/bin/activate       # Mac / Linux
 
# 3. Install packages (first install takes a few minutes: PyTorch is large)
pip install -r requirements.txt
```
 
### Groq key (only needed for the online agent)
 
1. Create a free key at <https://console.groq.com>.
2. Copy `.env.example` to `.env` and fill it in:
```
GROQ_API_KEY=your_key_here
GROQ_MODEL=<a current model name from console.groq.com/docs/models>
```
 
Everything except the online agent works without a key. Without one, the agent answers in offline mode.
 
The first run downloads the `all-MiniLM-L6-v2` embedding model (about 90 MB).
 
---
 
## How to run
 
```bash
# Process the day: logs, alerts, SQLite index, ChromaDB index
python src/main.py
 
# Read-only demo queries (time, object, location, meaning)
python src/demo_queries.py
 
# Context memory demo
python src/context.py
 
# Chat with the agent (follow-up questions)
python src/chat.py              # uses Groq
python src/chat.py --offline    # no API, keyword router
 
# Tests
pytest -v -m "not slow"         # fast tests, about 30 seconds
pytest -v -s -m slow            # embedding and scale tests, about 70 seconds

# Web app (the Drone Watch interface), then open http://127.0.0.1:7860
pip install fastapi "uvicorn[standard]"
python app.py

```
 
`main.py` rebuilds `data/drone.db` and the Chroma index at the start of every run, so results are repeatable.
 
### Example output (`python src/main.py`)
 
```
Person standing at Main Gate, 00:01.
ALERT [HIGH]: Person loitering at Main Gate, 00:01.
Person pacing at Main Gate, 00:06.
Person pacing at Main Gate, 00:11.
ALERT [MEDIUM]: Person loitering at Main Gate, 00:11.
White Car parked at Back Perimeter, 02:30.
ALERT [MEDIUM]: Unknown vehicle at night at Back Perimeter, 02:30.
Blue Ford F150 parked at Garage, 12:00.
Blue Ford F150 spotted at Garage, 17:30.
ALERT [LOW]: Repeat visitor: Blue Ford F150 seen 2 times today (12:00, 17:30).
Silver Car spotted at Parking Area, 08:00.
ALERT [LOW]: Repeat visitor: Silver car seen 2 times today (08:00, 17:45).
Person at Main Gate, 21:00.
ALERT [HIGH]: Returning person at Main Gate: 2 night-hour visits today (00:01, 21:00).
ALERT [HIGH]: Gate open at night at Main Gate, 23:15.
 
=== Summary ===
Frames processed: 50
Total alerts: 7   (HIGH 3, MEDIUM 2, LOW 2)
```
 
_Replace this block with your own latest output if the wording differs._
 
### Example questions for the agent
 
```
What vehicles came today?
Did the blue truck enter twice?
Was there anything suspicious at night?
What happened right after that?
summary
```
 
---
 
## Project structure
 
```
drone-analyst/
├── data/
│   ├── sample_data.json      # 50 simulated frames covering one day
│   └── bad_data.json         # deliberately invalid entries for error-handling tests
├── src/
│   ├── models.py             # Frame, DetectedObject, Alert dataclasses
│   ├── pipeline.py           # load and validate frames, extract objects, format log lines
│   ├── alerts.py             # rule engine (R-A to R-F) with a CONFIG dict
│   ├── database.py           # SQLite frame index and queries
│   ├── semantic_index.py     # ChromaDB semantic search
│   ├── tools.py              # six plain-Python tools used by the agent
│   ├── context.py            # context memory (day facts, alerts, rolling conversation)
│   ├── agent.py              # LangChain + Groq agent with offline fallback
│   ├── chat.py               # command-line chat
│   ├── main.py               # runs the whole pipeline
│   └── demo_queries.py       # read-only demo queries
├── tests/                    # pytest suite
├── docs/                     # feature spec, architecture, testing, report
├── NOTES.md                  # log of AI tool use
└── requirements.txt
```
 
---
 
## Design decisions
 
| Decision | Why | What I rejected |
|---|---|---|
| Text-simulated frames | Allowed by the assignment. Stock video has no real telemetry, so any timestamps would be invented anyway | Real video only: too risky for the time available |
| SQLite plus ChromaDB | SQLite for exact filters (time, object, location). ChromaDB for meaning-based search. Exact filters in a vector index can miss valid rows | One database for both |
| SQLite is the source of truth | Each frame has an `index_status`. If the Chroma write fails, the frame is still searchable and can be re-indexed | Writing to both stores without a status |
| Rule-based alerts, never the LLM | Predictable, testable and instant. An LLM could give different severities for the same input | Letting the LLM classify events |
| Agent is optional | A security system should keep working when the network or API fails. The offline keyword router answers from the same tools | Making every answer depend on Groq |
| Groq only | Free and fast. No large local model download | Local Ollama model |
| Plain-Python extraction | No LLM latency or hallucination inside the data pipeline | LLM-based extraction |
| LangChain with six tools | The assignment names it, and a few well-described tools keep routing simple | A larger multi-step agent |
 
An independent critique of the first architecture was requested from two other AI assistants (Gemini and ChatGPT). Six of their points changed the design: the `index_status` column, the SQL versus vector split, a sliding window for loitering, one alert per frame at the highest severity, the LLM never deciding alerts, and the optional agent. A rewrite to DuckDB and a rewrite without LangChain were rejected as too large for the time. Details are in `docs/architecture.md`.
 
---
 
## Testing
 
The test suite is in `tests/`. Fast run: **59 passed, 1 skipped** (a live Groq test that only runs when `RUN_LIVE_TESTS=1`). Slow run (embedding model and scale tests): **9 passed**.
 
- Unit tests for the pipeline, alert rules, database and semantic index
- The LLM is replaced by a fake model in agent tests, so the suite runs offline
- No test touches the real `data/drone.db`
- Scale test: 5,000 frames ingested in under a second and queried in milliseconds (measured numbers in `docs/testing.md`)
See [`docs/Testing/testing.md`](docs/Testing/testing.md) for the test table, dynamic-input scenarios, bugs found, and limitations.
 
---
 
## AI tools used and their impact
 
| Tool | Used for | What I changed myself |
|---|---|---|
| Claude (claude.ai) | Planning, architecture, reviewing code and test failures, drafting documentation | _fill in from NOTES.md_ |
| Claude Code | First drafts of pipeline, database, agent, tools and tests | _fill in: bug fixes, rules, wording_ |
| Gemini | Generating `sample_data.json`, independent architecture critique | _fill in: edits to the data_ |
| ChatGPT | Independent architecture critique, debugging a path error | _fill in_ |
 
A line-by-line log of each AI session is in [`docs/Project-Documentation/NOTES.md`](docs/Project-Documentation/NOTES.md). AI-generated code was run, checked and corrected by me. Examples of what testing caught: an off-by-one in the alert dedupe window, a database key that crashed on two same-type objects in one frame, stale alerts left in the database after a rule change, and a returning-person rule that paired visits from different nights. The returning-person rule (R-F) in its current form is my own design choice.
 
---
 
## Limitations
 
- Frame descriptions are simulated text, so object detection accuracy is not measured on real video.
- Night hours (21:00 to 05:00) and the loitering definition (3 frames in 15 minutes) are assumptions. Both are configurable.
- Repeat-vehicle identity uses color and make, and falls back to type when those are missing, so two different grey cars can look like one vehicle.
- R-F counts night-hour visits across a single day. A multi-day system would need real dates.
- Semantic search reads wording: the 00:01 "standing" frame ranks just below the "pacing" frames for the query "suspicious person".
- The objects table keeps one row per detected object but the extractor finds at most one match per vehicle phrase.
- The agent's answer wording is not validated in tests, because the LLM is mocked.
## Future work
 
- - **Real-video prototype (experimental):** I tried a separate [Drone Video Lab](https://github.com/SubratGupta0506/drone-video-lab) prototype using OpenCV and BLIP to generate captions from video frames, then tested simple alert rules on those captions. It is currently a standalone project; integrating it into Drone Watch is planned future work.
- Batch the embedding step (indexing 500 frames took about 28 seconds)
- Object tracking and re-identification across frames
- Video-level summarization instead of a day summary built from counts
- Real alert delivery (SMS or email) and a dashboard
- Multi-day data with real dates and multi-drone support
 
