"""Shared fixtures for drone analyst tests."""
import json
import pytest
import logging
import tempfile
from pathlib import Path

from models import Frame, DetectedObject, Alert
from alerts import AlertEngine
from database import FrameDB
from pipeline import extract_objects


@pytest.fixture
def sample_frames():
    """Load sample frames from sample_data.json."""
    data_path = Path(__file__).parent.parent / "data" / "sample_data.json"
    with open(data_path, encoding="utf-8") as f:
        raw = json.load(f)
    frames = []
    for item in raw:
        h, m = map(int, item["time"].split(":"))
        minutes = h * 60 + m
        pos = item.get("position", {})
        frame = Frame(
            frame_id=item["frame_id"],
            time=item["time"],
            minutes=minutes,
            location=item["location"],
            altitude_m=item.get("altitude_m", 0.0),
            x=pos.get("x", 0.0),
            y=pos.get("y", 0.0),
            description=item.get("description", ""),
        )
        frames.append(frame)
    frames.sort(key=lambda f: f.minutes)
    return frames


@pytest.fixture
def db():
    """Fresh in-memory FrameDB for each test."""
    test_db = FrameDB(":memory:")
    yield test_db
    test_db.close()


@pytest.fixture
def alert_engine():
    """Fresh AlertEngine for each test."""
    return AlertEngine()


@pytest.fixture
def embedding_model(tmp_path):
    """Session-scoped embedding model fixture so it loads once."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer("all-MiniLM-L6-v2")
    return model


def extract_objects_from_time_location(start_time: str, location: str, description: str):
    """
    Helper to build a Frame plus its objects from time/location/description.
    Returns (frame, objects) tuple.
    """
    h, m = map(int, start_time.split(":"))
    minutes = h * 60 + m
    frame = Frame(
        frame_id=0,  # Will be set by caller if needed
        time=start_time,
        minutes=minutes,
        location=location,
        altitude_m=0.0,
        x=0.0,
        y=0.0,
        description=description,
    )
    objects = extract_objects(description)
    return frame, objects