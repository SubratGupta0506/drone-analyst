# Architecture and Design

![System architecture](architecture_system.png)
![Frame processing flow](frame_processing.png)
![Alert rules](alert_rules.png)
![SQLite data model](sqlite_data_model.png)
![Agent and context flow](agent_context_flow.png)

The images above are the design artifacts. The Mermaid versions below are the editable sources and render directly on GitHub.

## 1. System architecture

```mermaid
flowchart LR
  A[Telemetry: time, location, altitude] --> C[Ingestion: validate and sort by time]
  B[Frame descriptions: simulated text now, VLM captions later] --> C
  C --> D[Object extractor: plain Python]
  D --> E[(SQLite frame index)]
  D --> F[(ChromaDB semantic index)]
  D --> G[Alert rule engine: R-A to R-F]
  G --> H[Alert tickets and log]
  E --> T[Agent tools: 6 functions]
  F --> T
  H --> T
  T --> I[LangChain agent with Groq LLM, offline keyword fallback]
  I --> J[Answers, recommendations, day summary]
  J --> K[Drone Watch web app: FastAPI and browser]
```

Python rules decide every alert. The LLM only answers questions from retrieved records.

## 2. Frame processing flow

```mermaid
flowchart TD
  S[Frame arrives] --> V{Valid time and description?}
  V -- No --> W[Log warning and skip frame]
  V -- Yes --> P[Extract objects: person, vehicle, color, make, activity]
  P --> I1[Store in SQLite and ChromaDB]
  I1 --> R[Run alert rules]
  R --> M{Any rule matched?}
  M -- No --> L[Write normal log line]
  M -- Yes --> H[Keep highest severity, mute repeats for 10 minutes]
  H --> A2[Write alert ticket]
  A2 --> L
  L --> N[Update context memory]
```

## 3. Alert rules

```mermaid
flowchart TD
  F1[New frame] --> RA{Person at Main Gate, night 21:00 to 05:00?}
  F1 --> RF{Person returns to Main Gate, 2nd night-hour visit?}
  F1 --> RD{Gate described as open, night?}
  F1 --> RB{Person in 3 frames within 15 min at a restricted place?}
  F1 --> RC{Unknown vehicle, night?}
  F1 --> RE{Same vehicle with known color or make seen again?}
  RA -- Yes --> HI[HIGH R-A]
  RF -- Yes --> HI2[HIGH R-F]
  RD -- Yes --> HI3[HIGH R-D]
  RB -- Yes --> ME[MEDIUM R-B]
  RC -- Yes --> ME2[MEDIUM R-C]
  RE -- Yes --> LW[LOW R-E]
  HI --> PICK[Highest severity wins, one alert per frame]
  HI2 --> PICK
  HI3 --> PICK
  ME --> PICK
  ME2 --> PICK
  LW --> PICK
```

Restricted places: Main Gate, Back Perimeter, Warehouse. Thresholds live in the `CONFIG` dictionary in `src/alerts.py`.

## 4. Data model (SQLite)

```mermaid
erDiagram
  FRAMES ||--o{ OBJECTS : contains
  FRAMES ||--o{ ALERTS : raises
  FRAMES {
    int frame_id PK
    text time
    int minutes_since_midnight
    text location
    real altitude
    real x
    real y
    text description
    text index_status
  }
  OBJECTS {
    int frame_id PK
    int obj_index PK
    text type
    text color
    text make
    text activity
  }
  ALERTS {
    int frame_id PK
    text rule PK
    text severity
    text message
    text time
  }
```

- frames(frame_id, time, minutes_since_midnight, location, altitude, x, y, description, index_status)
- objects(frame_id, obj_index, type, color, make, activity), primary key (frame_id, obj_index), so one frame can hold several objects of the same type
- alerts(frame_id, rule, severity, message, time), primary key (frame_id, rule), so re-running never duplicates an alert
- ChromaDB holds one embedding per frame, with the frame ID as its ID

## 5. Agent and context flow

```mermaid
flowchart TD
  Q[User question] --> CM[Context memory: day facts, alerts, last 6 turns, older turns summarized]
  CM --> AG[LangChain agent with Groq]
  AG <--> TC[Tool calls, max 5 rounds: search_by_object, search_by_time, search_by_meaning, get_alerts, vehicle_report, summarize_day]
  AG --> AN[Answer and Recommendation line]
  AN --> SV[Save turn to context memory]
  AG --> OFF{Groq unavailable or session limit reached?}
  OFF -- Yes --> KR[Offline keyword router]
  KR --> AN
```

## 6. Design decisions

| Decision | Why | Alternative I rejected |
|---|---|---|
| Text-simulated frames | Allowed by the assignment. Stock video has no real telemetry, so any timestamps would be invented | Real video only (too risky for the time) |
| SQLite plus ChromaDB | SQLite for exact queries (time, object, location). ChromaDB for meaning-based search | One database only (cannot do both well) |
| SQLite is the source of truth | `index_status` lets a frame stay searchable if the ChromaDB write fails | Writing to both stores with no status |
| Rule-based alerts | Predictable, testable and instant | LLM decides alerts (slow, inconsistent) |
| Groq LLM only for the agent | Free and fast. The core pipeline works without it, and the agent falls back to a keyword router | Local model (large download) |
| Six small agent tools | A few well-described tools keep routing simple and answers grounded in records | A larger multi-step agent |
| FastAPI plus a custom front end | Matches the Drone Watch design. Reuses the tested modules unchanged | Streamlit (could not match the design) |
| R-F counts night-hour visits per day | My own design choice: a person at 00:01 and again at 21:00 is a returning person. Real dates would be needed for multi-day data | Per-night sessions (originally built, then replaced) |
| R-E needs a known color or make | Two trucks with no color or make could be different vehicles, so no repeat is claimed | Matching on vehicle type alone (gave a false repeat alert) |
| Hugging Face ZeroGPU Space | Free hosting for a public link. A hidden Gradio app with a marker function satisfies its startup check. The app itself runs on CPU | Docker Space (paid), laptop with a tunnel (link dies when the laptop sleeps) |

## 7. AI validation

**Tools used:** Gemini and ChatGPT, as a second opinion on my own first design.

**Critique I received (summary):**

- Gemini: dual-write consistency between SQLite and ChromaDB; SQLite write locks under concurrent access; semantic search is poor for exact numeric filters; a frame-by-frame rule engine misses behaviour over time; extractor latency and errors cascade; a LangChain agent adds tool-routing overhead; Streamlit's rerun model causes friction; and a simpler alternative of one DuckDB database with direct Groq tool calling.
- ChatGPT: text descriptions limit accuracy, so label them as simulated; frames need reliable ordering and unique IDs; two indexes can drift apart, so keep SQLite as the source of truth with a status per frame; exact filters belong in SQL and meaning in ChromaDB; alerts need state, severity rules and deduplication; the LLM must never decide alert severity; Groq is an external dependency, so the agent must be optional; and the stack is large for a one-drone, one-day prototype.

**What I accepted:**

- SQLite is the source of truth. I added an `index_status` column so a failed ChromaDB write does not make a frame unsearchable.
- Exact filters (time, location) use SQL. ChromaDB handles only meaning-based search.
- Loitering uses a sliding-window state, not single frames.
- One alert per frame at the highest severity, with deduplication.
- The LLM never decides alerts. Python rules do. The LLM only answers questions from retrieved records.
- The agent is optional: if Groq fails, the pipeline, search and an offline keyword router still work.
- Frame descriptions are labelled as simulated everywhere, including the web app.

**What I rejected and why:**

- Replacing everything with DuckDB: too large a rewrite for the time, and SQLite plus ChromaDB is simpler to explain and test. Listed as future work.
- SQLite write-lock concern: one drone and one day of data has no concurrent writers.
- Dropping LangChain: the assignment names it, and the agent uses only six small tools.
- LLM-based extraction latency: not applicable, because extraction is plain Python.
- Streamlit rerun friction: avoided by moving to FastAPI and a custom page.

**What testing later found that the critiques did not:** a dedupe boundary error, an objects-table key that crashed on two same-type objects in one frame, stale alerts left in the database after a rule change, a false repeat-visitor alert for two different trucks, and the online agent choosing its own definition of night. Details are in `docs/testing.md`.