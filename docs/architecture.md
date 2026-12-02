![System architecture](architecture_system.png)
![Frame processing flow](frame_processing.png)
![Alert rules](alert_rules.png)
![SQLite data model](sqlite_data_model.png)
![Agent and context flow](agent_context_flow.png)
# Architecture and Design

## 1. System architecture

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
  J --> K[Streamlit app and CLI]
```

## 2. Frame processing flow

```mermaid
flowchart TD
  S[Frame arrives] --> V{Valid time and description?}
  V -- No --> W[Log warning and skip]
  V -- Yes --> P[Parse objects: person, vehicle, color, make, activity]
  P --> I1[Store in SQLite and ChromaDB]
  I1 --> R[Run alert rules]
  R --> M{Any rule matched?}
  M -- No --> L[Write normal log line]
  M -- Yes --> H[Pick highest severity and write alert]
  H --> L
  L --> N[Update context memory]
```

## 3. Alert rule decision flow

```mermaid
flowchart TD
  F1[New frame] --> N1{Time between 21:00 and 05:00?}
  N1 -- Yes --> PG{Person near gate?}
  PG -- Yes --> HI[HIGH: person near main gate at night]
  N1 -- Yes --> UV{Unknown vehicle?}
  UV -- Yes --> ME[MEDIUM: unknown vehicle at night]
  N1 -- Yes --> GO{Gate open?}
  GO -- Yes --> HI2[HIGH: gate open at night]
  F1 --> LO{Person in 3 or more frames at one place within 15 min?}
  LO -- Yes --> ME2[MEDIUM: loitering at restricted location]
  F1 --> RV{Same vehicle seen 2 or more times?}
  RV -- Yes --> LW[LOW: repeat visitor]
```

## 4. Data model (SQLite)

- frames(frame_id, time, minutes_since_midnight, location, altitude, x, y, description, index_status)
- objects(id, frame_id, type, color, make, activity)
- alerts(id, frame_id, rule, severity, message, time)

## 5. Design decisions

| Decision | Why | Alternative I rejected |
|---|---|---|
| Text-simulated frames | Allowed by the assignment; stock video has no real telemetry | Real video only (too risky for the time) |
| SQLite plus ChromaDB | SQLite for exact queries (time, object); ChromaDB for meaning | One database only (cannot do both well) |
| Rule-based alerts | Predictable, testable, instant | LLM decides alerts (slow, inconsistent) |
| Groq LLM only for the agent | Free and fast; core pipeline works without it | Local model (large download) |
| Streamlit app | Quick to build and deploy free | Full web framework (too slow to build) |

## 6. AI validation

**Tool used:** Gemini and ChatGPT (a second opinion on my own design)

**Critique I received:** (paste both answers, or a short summary of each)

**What I accepted:**
- SQLite is the source of truth. I added an index_status column so a failed
  ChromaDB write does not make a frame unsearchable.
- Exact filters (time, location, altitude) use SQL; ChromaDB handles only
  meaning-based search.
- Loitering uses a sliding-window state, not single frames.
- One alert per frame at the highest severity, with deduplication.
- The LLM never decides alerts; Python rules do. The LLM only answers
  questions from retrieved records.
- The agent is optional: if Groq fails, the pipeline and search still work.

**What I rejected and why:**
- Replacing everything with DuckDB: too large a rewrite for the time, and
  SQLite plus ChromaDB is simpler to explain and test. Listed as future work.
- SQLite write-lock concern: one drone and one day of data has no
  concurrent writers.
- Dropping LangChain: the assignment names it, and I limit it to 4 tools.
- LLM-based extraction latency: not applicable, I parse with plain Python.