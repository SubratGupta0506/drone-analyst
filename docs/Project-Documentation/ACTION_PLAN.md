Drone Security Analyst Agent - Master Action Plan 

# Drone Security Analyst Agent: Master Action Plan 

**Purpose of this file:** A complete, step-by-step plan for the FlytBase "AI Engineer" assignment. It follows the assignment document line by line. Upload it to any AI assistant (Claude, Gemini, ChatGPT, Cursor, Windsurf) and say: _"Read this plan. Help me do the current phase. Give complete code and explain it simply."_ 

## 0. Instructions for the AI assistant reading this 

- The user is a candidate doing a take-home assignment. Explain in **simple language** . Use **only free tools** (no paid APIs, no paid plans). 

- Give **complete files** , not fragments, and say exactly **where to save each file** and **which command to run** . 

- Work **one phase at a time** . Ask the user which phase they are on if unclear. 

- Every piece of code must be understandable by the candidate, because reviewers may ask about it. Add short comments. 

- After each phase, remind the user to update `NOTES.md` (what AI generated, what the user changed) and to `git commit` . 

- Never invent features outside this plan unless the user asks. 

## 1. Assignment summary (in simple words) 

Build a **prototype of a Drone Security Analyst Agent** for a docked drone that watches a fixed property every day. It should: 

1. Take drone **telemetry** (time, location, altitude, position) and **video frames** . 

2. **Understand** what is in the frames (people, vehicles, activity) and **log** it with context, so it can be recalled later (example: "a blue Ford F150 entered twice today"). 

3. Raise **immediate alerts** from rules (example: "person loitering at midnight near main gate"). 

4. **Index video frame by frame** in a database or search tool so frames can be searched later. 

5. Be built **with AI-assisted tools** (Claude Code, Cursor, Windsurf, Lovable, Replit and similar), and the candidate must **document how those tools helped** . 

Page 1 of 16 

Drone Security Analyst Agent - Master Action Plan 

The assignment says it should be hard but doable in the time limit when AI tools are used well. It also says the candidate should show passion, commitment, ownership and efficient execution. 

## 2. Free tool stack (decisions already made) 

|Need|Free tool|Notes|
|---|---|---|
|Language|Python 3.10+||
|AI coding help|Claude.ai free, Cursor Hobby,<br>Windsurf free, Gemini AI Studio,<br>ChatGPT free, GitHub Copilot Free|Rotate when a limit is hit|
|Database /<br>indexing|**SQLite**(built into Python)|Exact search by time, object,<br>location|
|Semantic<br>search|**ChromaDB**+**sentence-transformers**<br>(<br>`all-MiniLM-L6-v2`)|"suspicious person" finds "man<br>loitering"|
|Agent<br>framework|**LangChain**|The assignment mentions it|
|Agent LLM|**Groq free API**(key from<br>console.groq.com) or**Ollama**(local,<br>`llama3.2`)|Groq is faster to set up|
|Video<br>(optional)|**OpenCV**to extract frames,**BLIP**<br>(<br>`Salesforce/blip-image-`<br>`captioning-base`) to caption them|Use Google Colab free GPU if<br>the laptop is slow|
|Test videos|Pexels, Pixabay, Mixkit, Coverr;<br>datasets VisDrone, UAVDT, Stanford<br>Drone|Download only small clips|
|Tests|Pytest||
|Diagrams|Mermaid, draw.io, Excalidraw||
|Screen<br>recording|OBS Studio or Loom free|Must include voiceover|
|Code hosting|GitHub (free private repo)||



Page 2 of 16 

Drone Security Analyst Agent - Master Action Plan 

|Need|Free tool|Notes|
|---|---|---|
|Report|Write in Claude Doc, Google Docs or<br>Word, export to PDF||



### How to make AI limits last 

1. Ask for a whole file per message, not many tiny questions. 

2. Start a **new chat per module** (database, alerts, agent, tests). 

3. Paste only the relevant code and the exact error message. 

4. Keep `NOTES.md` as a running log. 

5. When a tool hits its limit, switch tools and paste this plan plus a short status. 

6. Save good prompts in `docs/prompts.md` (also useful for the report). 

## 3. Final repository structure 

- `drone-analyst/ ├── data/ │   ├── sample_data.json        # simulated telemetry + frame descriptions │   ├── videos/                 # optional real clips (do NOT push big files) │   └── frames/                 # optional extracted frames ├── src/ │   ├── models.py               # Frame, Event, Alert data classes │   ├── pipeline.py             # read data, extract objects, log events │   ├── database.py             # SQLite frame index + queries` 

- `│   ├── alerts.py               # rule engine` 

- `│   ├── semantic_index.py       # ChromaDB semantic search` 

- `│   ├── agent.py                # LangChain agent (Q&A, summary)` 

- `│   ├── context.py              # context/memory management` 

- `│   ├── video_to_frames.py      # optional OpenCV + BLIP (VLM script)` 

- `│   └── main.py                 # runs everything` 

- `├── tests/ │   ├── test_pipeline.py │   ├── test_database.py │   ├── test_alerts.py │   ├── test_semantic.py │   └── test_agent.py ├── docs/ │   ├── feature_spec.md` 

Page 3 of 16 

Drone Security Analyst Agent - Master Action Plan 

```
│   ├── architecture.md         # Mermaid diagrams
│   ├── testing.md
│   ├── prompts.md
│   └── report.pdf
├── README.md
├── NOTES.md
├── requirements.txt
└── .env.example                # GROQ_API_KEY=...
```

## 4. Phase-by-phase action plan 

Each phase lists **What** , **Where** , **How** , and **Done when** . Phases map to the assignment text, shown as _Assignment line_ . 

### Phase 1: Setup 

_Assignment line: "You are responsible for setting up your environment (Python, Hugging Face Transformers, LangChain, OpenCV) and sourcing the dataset and tools yourself. Include setup instructions in your GitHub README."_ 

#### **Do:** 

1. Install Python 3.10+, Git, and VS Code (or Cursor). 

2. On GitHub create a **private** repo `drone-analyst` . 

3. In the repo go to Settings, then Collaborators, then Add people, and add **assignments@flytbase.com** . Do it now so it is not forgotten. 

4. Clone locally, create the folders from Section 3. 

5. Create a virtual environment: `python -m venv venv` , then activate it (Windows: `venv\Scripts\activate` ; Mac/Linux: `source venv/bin/activate` ). 

6. Create `requirements.txt` : 

Page 4 of 16 

Drone Security Analyst Agent - Master Action Plan 

```
langchain
langchain-groq
langchain-community
chromadb
sentence-transformers
pytest
python-dotenv
opencv-python
transformers
torch
pillow
```

7. Run `pip install -r requirements.txt` . 

8. Get a free Groq key at console.groq.com and put it in `.env` as `GROQ_API_KEY=...` . Add `.env` , `venv/` , `data/videos/` to `.gitignore` . 

9. Create `NOTES.md` with headings: _Date, Tool used, Prompt, What AI produced, What I changed_ . 

**Done when:** `python -c "import langchain, chromadb"` runs without error and the repo has a first commit. 

### Phase 2: Feature spec 

_Assignment line, Requirement 1: "Write a short feature spec defining the agent's value to property owners (e.g., 'enhances security with automated monitoring') and 2 to 3 key requirements."_ 

**Where:** `docs/feature_spec.md` (one page). 

#### **Content:** 

- **Problem:** property owners cannot watch cameras 24/7. 

- **Value:** automated monitoring, instant alerts, searchable history, fewer missed incidents, less manual review time. 

**Users:** property owner, security manager. 

- **Key requirements (3):** 

1. **R1 Real-time alerts:** raise an alert within one processing step when a rule is broken (for example person near gate at night). 

2. **R2 Searchable memory:** every frame is logged with timestamp, location, objects and description and can be queried by time, object, location or meaning. 

Page 5 of 16 

Drone Security Analyst Agent - Master Action Plan 

3. **R3 Pattern awareness:** detect repeats (same vehicle twice) and answer naturallanguage questions about the day. 

- **Out of scope:** real drone control, real-time streaming, facial recognition. 

- **Success measures:** all test cases pass; alerts correct on the sample day; queries return correct rows. 

**Done when:** file saved and committed. 

### Phase 3: Architecture and design 

_Assignment line, Requirement 2: "Propose a simple architecture for processing telemetry and video (e.g., data pipeline, storage, alert system). Use AI to suggest or validate it."_ 

**Where:** `docs/architecture.md` . Ask an AI: _"Suggest a simple architecture for this drone analyst, then critique it and list weaknesses."_ Save the AI suggestion and the critique, and note what you accepted or rejected (this proves the "use AI to suggest or validate" requirement). 

#### **Architecture (Mermaid, paste into docs and export as PNG):** 

```
flowchart LR
  A[Telemetry stream: time, location, altitude] --> C[Ingestion and sync by
timestamp]
  B[Video frames: text descriptions or real frames] --> V[Frame describer:
text parser or BLIP VLM]
  V --> C
  C --> D[Object and event extractor]
  D --> E[(SQLite frame index)]
  D --> F[(ChromaDB vector index)]
  D --> G[Alert rule engine]
  G --> H[Alert log and console notification]
  E --> I[LangChain agent]
  F --> I
  H --> I
  I --> J[Answers, daily summary, follow-up Q&A]
```

Also draw a **flowchart** of one frame's journey (frame arrives, parse, extract objects, store, check rules, alert or log) and a **data model** (table columns). Design decisions to explain: why SQLite plus ChromaDB (exact versus semantic search), why rules-based alerts (predictable and testable), why text-simulated frames (no real telemetry from stock video), why Groq (free and fast). 

Page 6 of 16 

Drone Security Analyst Agent - Master Action Plan 

**Done when:** the architecture diagram, frame flowchart and decisions list are in `docs/architecture.md` . 

### Phase 4: Simulated data 

_Assignment line, Requirement 3: "Simulate video frames with text descriptions (e.g., 'Frame 1: Blue truck at gate') and telemetry (e.g., 'Time: 00:01, Location: Gate')."_ and _Problem Statement 1: "Process simulated drone telemetry data and video frames."_ 

**Where:** `data/sample_data.json` . Create 40 to 60 entries covering 24 hours. Each entry: 

```
{
  "frame_id": 1,
  "time": "00:01",
  "location": "Main Gate",
  "altitude_m": 25,
  "position": {"x": 12.4, "y": 8.1},
  "description": "Person standing near the main gate, not moving"
}
```

#### **Scenarios that must be included:** 

- Person loitering at the main gate at 00:01 and again at 00:05 (alert) 

- Blue Ford F150 at garage at 12:00 and again at 17:30 (logged, repeat entry) 

- Delivery van in the morning, staff car arriving and leaving (normal) 

- Unknown white sedan at 02:30 near the perimeter (night alert) 

- Gate left open at night (alert) 

- Empty-scene frames, so the system handles "nothing happening" 

- A few frames with wording variations ("man", "person", "pickup truck", "F150") to test object extraction 

Ask an AI to generate the JSON, then **check and edit it yourself** . Also add 3 deliberately bad entries in a separate file `data/bad_data.json` (missing time, empty description) for error-handling tests. 

**Done when:** the JSON loads in Python with `json.load` and covers every scenario above. 

Page 7 of 16 

Drone Security Analyst Agent - Master Action Plan 

### Phase 5: Core development 

_Assignment lines: "Implement a prototype in a language of your choice (e.g., Python)."_ and _Problem Statement 2: "Analyze video content to identify objects or events (e.g., vehicles, people) and log them with context."_ and _Requirement 3: "Use AI to generate at least one component (e.g., object detection logic, alert rules)."_ 

#### **Files and responsibilities:** 

1. `models.py` : dataclasses `Frame(frame_id, time, location, altitude, position, description)` , `DetectedObject(type, color, make, count)` , `Event` , `Alert(rule, severity, message, time, location, frame_id)` . 

2. `pipeline.py` : 

   - load and validate JSON (skip bad entries, log a warning, never crash) sort frames by time 

   - extract objects from description: type (person, car, truck, van, sedan), color, make/model (Ford F150), activity (standing, loitering, entering, leaving, open) output log lines such as `Blue Ford F150 spotted at Garage, 12:00.` 

3. `alerts.py` (rule engine, **have AI generate this, then customize one rule yourself** ): 

   - **R-A** Person at gate or perimeter between 22:00 and 05:00 means "Person loitering at Main Gate, 00:01" (HIGH) 

   - **R-B** Person seen at same location in 2 or more frames within 10 minutes at night means escalate 

   - **R-C** Unknown vehicle at night means alert (MEDIUM) 

   - **R-D** Gate open at night means alert (HIGH) 

   - **R-E** Same vehicle seen 2 or more times in the day means "repeat visitor" log entry (INFO) 

make rules configurable in a dict or YAML, so night hours are not hardcoded 

4. `main.py` : loads data, runs pipeline, stores frames, runs alerts, prints logs and alerts. 

#### **Expected output samples to match the assignment:** 

- Log: `Blue Ford F150 spotted at Garage, 12:00.` 

Alert: `ALERT [HIGH]: Person loitering at Main Gate, 00:01.` 

**Done when:** `python src/main.py` prints logs and alerts for the full sample day. 

Page 8 of 16 

Drone Security Analyst Agent - Master Action Plan 

### Phase 6: Cross-domain indexing 

_Problem Statement 4 and Requirement 4: "Explore indexing video frame-by-frame (e.g., using a database or search tool), even if this is new to you, and use AI to learn and implement it. Build a basic frame-by-frame indexing system (e.g., store frames in a database with timestamps)."_ 

#### **Step A: SQLite index (** **`database.py` ):** 

- Table `frames(frame_id, time, minutes_since_midnight, location, altitude, x, y, description)` 

- Table `objects(id, frame_id, type, color, make, activity)` linked to frames 

- Table `alerts(id, frame_id, rule, severity, message, time)` 

- Functions: `add_frame()` , `by_time(start, end)` , `by_object(type)` , 

- `by_location(name)` , `by_object_and_time()` , `get_alerts()` 

- Required query examples: "show all truck events", "what happened between 00:00 and 01:00", "all frames at Garage" 

#### **Step B: Semantic index (** **`semantic_index.py` ):** 

- Embed each frame description with `sentence-transformers` and store in a ChromaDB collection with metadata (time, location, frame_id) 

- Function `semantic_search(query, n=5)` 

- Demo: query "suspicious activity at night" returns the loitering frames even without the word "suspicious" 

**Learning step (document it):** Ask an AI: _"Explain frame-by-frame video indexing, timestamps, and vector search to a beginner, with a small example."_ Put a short summary of what you learned in the report. 

**Done when:** you can run all three example queries and the semantic query and get correct results. 

### Phase 7: Real-video path (optional extra, do after the core works) 

_Assignment hints: "VLM scripts", "Why CLIP vs. BLIP?", "frame descriptions"._ 

- Download 1 to 3 short clips (10 to 30 seconds) from Pexels or Pixabay (search "aerial parking lot", "gate security", "driveway"). 

Page 9 of 16 

Drone Security Analyst Agent - Master Action Plan 

- `video_to_frames.py` : OpenCV extracts one frame every 2 seconds, BLIP writes a 

- caption, assign simulated telemetry (time, location, altitude), then write the same JSON format as Phase 4. 

- Run the rest of the pipeline unchanged. Use Google Colab free GPU if slow. 

- Report assumption: stock clips have no real telemetry, so timestamps and locations are simulated. 

- Report justification: BLIP generates captions (text), CLIP only matches images to text labels, so BLIP suits "describe each frame". 

### Phase 8: Agent, context management, and bonus features 

_Assignment lines: "LangChain agent code, context management implementation", "Agent uses context throughout the video", "agent provides relevant recommendations", Bonus: "video summarization" and "answer follow-up questions"._ 

#### **`agent.py` (LangChain with Groq or Ollama) with tools:** 

- `search_frames_by_object(object)` calls SQLite 

- `search_frames_by_time(start, end)` calls SQLite 

- `semantic_search(query)` calls ChromaDB 

- `get_alerts(severity)` returns alerts 

- `summarize_day()` returns a one-sentence summary **(Bonus 1)** 

#### **`context.py` (context management):** 

- keep a rolling memory of the day: counts per vehicle, last seen time and place per object, open alerts, list of conversation turns 

- when the log gets long, summarize older frames into a short summary and keep recent frames in detail (this shows scalability) 

#### **Agent behaviors to demonstrate:** 

- Answer follow-up questions **(Bonus 2)** : "What objects were in the video?", "Did the blue truck enter twice?", "Anything suspicious at night?", "What happened at the gate after midnight?" 

- Give **recommendations** : "Review gate footage from 00:01 to 00:10 and consider sending the drone to inspect the main gate." 

- **Scalability test:** generate 1,000 to 5,000 synthetic frames with a script, time ingestion and query speed, record the numbers for the report and video. 

Page 10 of 16 

Drone Security Analyst Agent - Master Action Plan 

**Done when:** you can ask 5 follow-up questions in a row and the agent uses earlier context correctly. 

### Phase 9: QA and testing 

_Assignment line, Requirement 5: "Create test cases to verify functionality (e.g., 'truck logged correctly,' 'alert triggered at midnight'). Use AI to assist."_ and _"Explain how you validated the system's functionality, including test cases or scenarios for dynamic inputs and emergency responses."_ 

**Where:** `tests/` using pytest, plus `docs/testing.md` . 

|ID|Test|Expected|
|---|---|---|
|T1|Truck description is parsed|Object type truck, color blue, make Ford<br>F150|
|T2|Truck logged correctly|Log line<br>`Blue Ford F150 spotted at`<br>`Garage, 12:00.`|
|T3|Person at gate at 00:01|Loitering alert raised|
|T4|Person at gate at 12:00|No alert|
|T5|Same truck twice|Repeat-visitor entry with count 2|
|T6|Unknown vehicle at 02:30|Night alert|
|T7|Gate open at night|HIGH alert|
|T8|Query by object "truck"|Only truck frames returned|
|T9|Query by time 00:00 to 01:00|Only frames in that range|
|T10|Query by location|Correct rows|
|T11|Semantic search "suspicious person"|Loitering frame in top results|
|T12|Bad or missing fields (<br>`bad_data.json`)|No crash, warning logged, valid rows<br>kept|
|T13|Empty input|Returns empty results, no crash|
|T14|Dynamic input: new frame added at<br>runtime|Indexed and alerted immediately|



Page 11 of 16 

Drone Security Analyst Agent - Master Action Plan 

|ID|Test|Expected|
|---|---|---|
|T15|Emergency scenario: several HIGH alerts<br>in sequence|All raised in order, none lost|
|T16|Time boundary (21:59, 22:00, 05:00, 05:01)|Rule applies exactly on boundaries|
|T17|Agent answers "what vehicles came<br>today"|Mentions truck, van, sedan|
|T18|Summary function|Returns one sentence|
|T19|Scale test|5,000 frames ingested and queried in<br>acceptable time|



Run `pytest -v` , save a screenshot of all green tests, and describe each test in `docs/testing.md` . Mock the LLM in agent tests so they run offline. 

### Phase 10: README 

_Assignment lines: "README File: Include detailed setup and running instructions. Explain your design decisions and architectural choices. Detail the AI tools you integrated, including their impact on your workflow."_ 

README sections, in order: 

1. Project overview and demo video links 

2. Features 

3. Architecture diagram and short explanation 

4. Setup instructions (Python version, venv, `pip install -r requirements.txt` , `.env` with Groq key, optional Ollama install) that work on a fresh clone 

5. How to run ( `python src/main.py` , agent command, pytest command, optional video command) 

6. Example output (logs, alerts, queries) 

7. Design decisions (SQLite versus ChromaDB, rules versus LLM alerts, text frames, Groq, LangChain) 

8. AI tools used and impact (table: tool, what it generated, what I changed, time saved) 

9. Testing summary with link to `docs/testing.md` 

10. Limitations and future work 

11. Honesty note about anything new to the candidate (LangChain, VLMs, vector DBs) 

Page 12 of 16 

Drone Security Analyst Agent - Master Action Plan 

### Phase 11: Design artifacts 

_Assignment line: "Submit flowcharts, system architecture diagrams, or any other design artifacts that illustrate your problem-solving process and overall system design."_ 

Create and save as PNG in `docs/` : (1) system architecture, (2) frame processing flowchart, (3) alert rule decision flow, (4) database schema diagram, (5) agent and context flow. Use Mermaid Live Editor (mermaid.live) to export images. 

### Phase 12: Demo videos (with voiceover) 

_Assignment lines: "Submit one or more videos (screen recordings) for each goal, showing video processing, context summaries, agent recommendations, scalability test, and innovative features (e.g., show frame descriptions, agent output, generated captions). Ensure that your demo video has your voiceover... Videos without a voiceover will lead to incorrect analysis."_ 

Record with OBS Studio, microphone on, and **speak throughout** . Make these videos: 

1. **Video 1, Processing:** show sample data, run `main.py` , show logs and alerts, show frame descriptions (and BLIP captions if done). 

2. **Video 2, Indexing and search:** show SQLite queries by time, object, location, and the semantic search. 

3. **Video 3, Agent:** show context summary, follow-up questions, recommendations, onesentence summary. 

4. **Video 4, Scalability and QA:** show the scale test numbers and `pytest` passing. 

5. **Video 5, Innovation (optional):** the real-video path or any extra feature you built. Upload to Google Drive or YouTube (unlisted). Set sharing to **anyone with the link can view** and test the links in a private window. 

### Phase 13: PDF report 

_Assignment lines: the Report section. The report has_ **_equal weight_** _to the code, so give it real time._ 

Sections: 

1. Problem and approach (summary) 

2. **Assumptions:** text-simulated frames, simulated telemetry, dataset choice, VLM selection, night hours, rule thresholds 

Page 13 of 16 

Drone Security Analyst Agent - Master Action Plan 

3. **Tool and configuration justification:** why BLIP versus CLIP, why SQLite plus ChromaDB, why this agent design, why Groq or Ollama, why LangChain 

4. **Results:** example frame descriptions, logs, alerts, agent answers, with references to video names and timestamps 

5. Testing and validation summary, including the scalability numbers 

6. **What could be better with more time:** real VLM on live video, stronger VLM, video summarization over whole clips, live streaming ingestion, object tracking and reidentification across frames, a real alert channel (SMS, email), a dashboard 

7. **How AI tools helped:** for example "Claude generated the alert rule engine, but I changed the night window and added the boundary tests" 

8. **Learning notes:** mention anything new to you (LangChain, VLMs, vector databases); the assignment says effort and learning approach count for novices 

9. Links to repo and videos 

Export as `docs/report.pdf` . 

### Phase 14: Submission 

_Assignment lines: "Submit your code through a private GitHub repository... Add assignments@flytbase.com as a contributor... Attach videos to the email or provide links to view them... Ensure appropriate viewing rights."_ 

Checklist: 

- Repo is **private** 

- `assignments@flytbase.com` added as collaborator 

- Repo contains: VLM scripts, LangChain agent code, context management, tests No API keys or `.env` committed (check git history) 

- README setup tested on a fresh clone 

- Diagrams, testing doc, and report PDF included 

- Video links set to view access and tested 

- Email sent with repo link, report, and video links 

## 5. Rules from the assignment to remember 

- The document is **confidential** : do not share it with anyone else, and destroy your copy after the assignment is done. 

Page 14 of 16 

Drone Security Analyst Agent - Master Action Plan 

- **Plagiarism leads to disqualification.** Write in your own words, understand all code, and credit AI use honestly. 

- Candidates new to LangChain or VLMs should **say so in the report** . 

- Use AI tools throughout and **document how they helped** . 

## 6. How the work is scored 

|Area|Weight|What to show|
|---|---|---|
|Correctness and model<br>performance|25%|Meaningful frame descriptions; relevant<br>agent recommendations|
|Reasoning and scalability|25%|Agent uses context across the whole day;<br>scale test|
|Experimentation and innovation|30%|Novel ideas (semantic search, context<br>compression, real-video path); strong report|
|Documentation and code quality|20%|Clear README, clean structure, detailed<br>report|



**Bonus points:** one-sentence video summary, and follow-up question answering (both in Phase 8). 

## 7. Master checklist 

- Phase 1 Setup 

- Phase 2 Feature spec 

- Phase 3 Architecture and design 

- Phase 4 Simulated data 

- Phase 5 Core pipeline and alerts 

- Phase 6 SQLite and ChromaDB indexing 

- Phase 7 Real-video path (optional) 

- Phase 8 Agent, context, summary, Q&A 

- Phase 9 Tests and testing doc 

- Phase 10 README 

- Phase 11 Design artifacts 

Page 15 of 16 

Drone Security Analyst Agent - Master Action Plan 

Phase 12 Videos with voiceover 

Phase 13 PDF report 

Phase 14 Submission 

## 8. Starter prompt to give any AI for each phase 

I am doing the FlytBase Drone Security Analyst Agent assignment using only free tools. I have attached my action plan. I am now on **Phase __** . Give me complete code files with file paths, the commands to run, and a simple explanation of how it works. After that, list what I should write in NOTES.md. 

Page 16 of 16 

