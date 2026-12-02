"""Drone Watch web server: a thin API over the existing, tested modules.
Run locally:  uvicorn server:app --port 7860
"""
import os
import re
import sys
import uuid
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent import DroneAgent
from alerts import CONFIG, AlertEngine, is_night
from database import FrameDB
from models import Frame
from pipeline import extract_objects, format_log, load_frames
from semantic_index import SemanticIndex
import tools

DATA = ROOT / "data"
DB_PATH = DATA / "drone.db"
CHROMA_PATH = DATA / "chroma"
SAMPLE = DATA / "sample_data.json"

STATE = {"frames": [], "log": [], "alerts": [], "sem": None}
SESSIONS = {}            # session id -> DroneAgent
MAX_SESSIONS = 40
ONLINE_QUESTIONS_PER_SESSION = 15


def build_state():
    """Process the sample day: SQLite, ChromaDB, log lines and alerts (same steps as main.py)."""
    DATA.mkdir(exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(DB_PATH) + suffix)
        if p.exists():
            p.unlink()
    db = FrameDB(str(DB_PATH))
    idx = SemanticIndex(str(CHROMA_PATH), daypart_tag=True)
    engine = AlertEngine()
    frames = load_frames(str(SAMPLE))
    log, alerts = [], []
    for fr in frames:
        objs = extract_objects(fr.description)
        db.add_frame(fr, objs)
        alert = engine.process(fr, objs)
        text = format_log(fr, objs)
        if alert and text.startswith("Nothing unusual"):
            # an alert fired on a frame with no detected objects (e.g. gate open): say what happened
            text = f"{fr.description.rstrip('.')} ({fr.location}, {fr.time})."
        log.append({"time": fr.time, "text": text})
        if alert:
            db.add_alert(alert)
            alerts.append(asdict(alert))
        idx.add_frame(fr, objs)
        db.mark_indexed(fr.frame_id)
    db.close()
    STATE.update(frames=frames, log=log, alerts=alerts, sem=idx)


@asynccontextmanager
async def lifespan(app):
    build_state()
    yield


app = FastAPI(title="Drone Watch", lifespan=lifespan)
if (ROOT / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(ROOT / "assets")), name="assets")


def counts():
    c = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for a in STATE["alerts"]:
        c[a["severity"]] += 1
    return c


def agent_mode():
    return "online" if os.getenv("GROQ_API_KEY") else "offline"


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/state")
def state():
    frames = STATE["frames"]
    last = frames[-1] if frames else None
    return {
        "frames": len(frames),
        "alerts": counts(),
        "last": {"time": last.time, "location": last.location, "altitude": last.altitude_m} if last else None,
        "sqlite_rows": len(frames),
        "chroma_rows": STATE["sem"].count() if STATE["sem"] else 0,
        "agent": agent_mode(),
        "summary": tools.summarize_day(),
    }


@app.get("/api/day")
def day():
    return {"log": STATE["log"], "alerts": STATE["alerts"], "summary": tools.summarize_day()}


@app.get("/api/search")
def search(start: str = "", end: str = "", obj: str = "", loc: str = "", q: str = ""):
    db = FrameDB(str(DB_PATH))
    try:
        if q.strip():                                   # search by meaning (ChromaDB)
            try:
                res = STATE["sem"].semantic_search(q, k=5)
            except Exception:                           # rebuild the handle if a tool closed it
                STATE["sem"] = SemanticIndex(str(CHROMA_PATH), daypart_tag=True)
                res = STATE["sem"].semantic_search(q, k=5)
            out = []
            for r in res:
                t = r["metadata"]["time"]
                row = db.conn.execute("SELECT description FROM frames WHERE frame_id = ?",
                                      (int(r["id"]),)).fetchone()
                out.append({"time": t, "location": r["metadata"]["location"],
                            "text": row[0] if row else r["document"],
                            "score": round(1 - r["distance"], 3),
                            "night": is_night(t, CONFIG["night_start"], CONFIG["night_end"])})
            return {"mode": "meaning", "rows": out}
        rows = db.by_time(start or "00:00", end or "99:99")   # exact filters (SQLite)
        if obj.strip():
            ids = {r["frame_id"] for r in db.by_object(obj.strip())}
            rows = [r for r in rows if r["frame_id"] in ids]
        if loc.strip():
            ids = {r["frame_id"] for r in db.by_location(loc.strip())}
            rows = [r for r in rows if r["frame_id"] in ids]
        return {"mode": "exact", "rows": [
            {"time": r["time"], "location": r["location"], "text": r["description"]} for r in rows]}
    finally:
        db.close()


class AskIn(BaseModel):
    question: str
    session: str = ""


@app.post("/api/ask")
def ask(body: AskIn):
    sid = body.session or str(uuid.uuid4())
    agent = SESSIONS.get(sid)
    if agent is None:
        if len(SESSIONS) >= MAX_SESSIONS:
            SESSIONS.pop(next(iter(SESSIONS)))
        agent = SESSIONS[sid] = DroneAgent()
        agent.n_asked = 0
    agent.n_asked += 1
    if agent.n_asked > ONLINE_QUESTIONS_PER_SESSION:    # protect the free API key
        agent.offline = True
    answer = agent.ask(body.question[:500])
    return {"session": sid, "answer": answer, "mode": "offline" if agent.offline else "online"}


class InjectIn(BaseModel):
    time: str
    location: str
    description: str


@app.post("/api/inject")
def inject(body: InjectIn):
    """Run one new frame through the rules, with the real day as history. Nothing is saved."""
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", body.time) or not body.description.strip():
        raise HTTPException(400, "Use time as HH:MM and give a description.")
    h, m = map(int, body.time.split(":"))
    minutes = h * 60 + m
    engine = AlertEngine()
    for fr in STATE["frames"]:
        if fr.minutes <= minutes:
            engine.process(fr, extract_objects(fr.description))
    frame = Frame(frame_id=9999, time=body.time, minutes=minutes, location=body.location[:40],
                  altitude_m=20.0, x=0.0, y=0.0, description=body.description[:300])
    objs = extract_objects(frame.description)
    alert = engine.process(frame, objs)
    return {"log": format_log(frame, objs), "objects": [asdict(o) for o in objs],
            "alert": asdict(alert) if alert else None}