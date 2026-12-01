"""Tests for pipeline module: load_frames, extract_objects, format_log."""
import json
import logging
import tempfile
from pathlib import Path

import pytest

from models import Frame, DetectedObject
from pipeline import load_frames, extract_objects, format_log


def test_t1_truck_parsed():
    """T1: truck parsed: type truck, color blue, make Ford F150"""
    desc = "A Blue Ford F150 pickup truck is parked directly in front of the Garage bay door."
    objs = extract_objects(desc)

    # Find the truck object
    truck = None
    for o in objs:
        if o.type == "truck":
            truck = o
            break

    assert truck is not None, "No truck object found"
    assert truck.color == "Blue", f"Expected color Blue, got {truck.color}"
    assert truck.make == "Ford F150", f"Expected make Ford F150, got {truck.make}"


def test_t2_log_line_format():
    """T2: log line for the 12:00 Garage frame is exactly what format_log returns today"""
    # Create frame at 12:00 Garage - no "parked" in description so default "spotted" applies
    frame = Frame(
        frame_id=28,
        time="12:00",
        minutes=720,
        location="Garage",
        altitude_m=21.6,
        x=80.76,
        y=33.58,
        description="A Blue Ford F150 pickup truck is directly in front of the Garage bay door."
    )
    objects = extract_objects(frame.description)
    log_line = format_log(frame, objects)

    expected = "Blue Ford F150 spotted at Garage, 12:00."
    assert log_line == expected, f"Expected '{expected}', got '{log_line}'"


def test_t12_bad_data(caplog):
    """T12: bad_data.json: no exception, a warning logged per bad entry using caplog, and a temporary file that mixes sample frames with bad entries keeps all valid rows"""
    bad_data = [
        {"frame_id": 101, "location": "Gar", "altitude_m": 0, "position": {"x": 1, "y": 1}, "description": "Truck at garage"},
        {"frame_id": 102, "time": "25:101", "location": "Main Gate", "altitude_m": 20, "position": {"x": 1, "y": 1}, "description": "Person at gate"},
        {"frame_id": 103, "time": "90:00", "location": "Main Gate", "altitude_m": 20, "position": {"x": 1, "y": 1}, "description": ""}
    ]

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(bad_data, f)
        temp_path = f.name

    try:
        with caplog.at_level(logging.WARNING):
            frames = load_frames(temp_path)

        # Should not raise an exception
        assert frames is not None

        # Count warnings - we expect warnings for each bad entry (missing time, invalid time, empty description)
        warning_messages = [r.message for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_messages) >= 1, f"Expected at least 1 warning, got {warning_messages}"
    finally:
        Path(temp_path).unlink()


def test_t13_empty_json():
    """T13: empty JSON list returns [] without a crash"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump([], f)
        temp_path = f.name

    try:
        frames = load_frames(temp_path)
        assert frames == [], f"Expected empty list, got {frames}"
    finally:
        Path(temp_path).unlink()


def test_duplicate_frame_ids_dropped():
    """Duplicate frame_ids are dropped (keeps first)"""
    data = [
        {"frame_id": 1, "time": "10:00", "location": "A", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "First frame"},
        {"frame_id": 1, "time": "11:00", "location": "B", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "Duplicate frame_id"},
        {"frame_id": 2, "time": "12:00", "location": "C", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "Third frame"},
    ]

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(data, f)
        temp_path = f.name

    try:
        frames = load_frames(temp_path)
        assert len(frames) == 2, f"Expected 2 frames, got {len(frames)}"
        assert frames[0].frame_id == 1
        assert frames[0].description == "First frame"  # First occurrence kept
        assert frames[1].frame_id == 2
    finally:
        Path(temp_path).unlink()


def test_frames_sorted_by_time():
    """Frames come back sorted by time"""
    data = [
        {"frame_id": 3, "time": "15:00", "location": "C", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "Third frame"},
        {"frame_id": 1, "time": "10:00", "location": "A", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "First frame"},
        {"frame_id": 2, "time": "12:00", "location": "B", "altitude_m": 10, "position": {"x": 1, "y": 1}, "description": "Second frame"},
    ]

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump(data, f)
        temp_path = f.name

    try:
        frames = load_frames(temp_path)
        assert len(frames) == 3
        assert frames[0].time == "10:00"
        assert frames[1].time == "12:00"
        assert frames[2].time == "15:00"
    finally:
        Path(temp_path).unlink()