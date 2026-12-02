"""Tests for database module: FrameDB class."""
import sqlite3
import time

import pytest

from alerts import AlertEngine
from database import FrameDB
from models import Alert, DetectedObject, Frame
from pipeline import extract_objects


def make_frame(fid, t="10:00", loc="Garage", desc="Test frame"):
    h, m = map(int, t.split(":"))
    return Frame(frame_id=fid, time=t, minutes=h * 60 + m, location=loc,
                 altitude_m=20.0, x=1.0, y=1.0, description=desc)


def test_t8_truck_stored_and_found_by_object():
    """T8: a truck frame is stored and returned by by_object('truck')"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1, "12:00", "Garage", "A Blue Ford F150 is parked."),
                 [DetectedObject(type="truck", color="Blue", make="Ford F150")])
    assert db.frame_count() == 1
    rows = db.by_object("truck")
    assert [r["time"] for r in rows] == ["12:00"]
    db.close()


def test_t9_time_range_start_inclusive_end_exclusive():
    """T9: by_time('00:00','01:00') includes 00:01 and 00:30, excludes 01:00"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1, "00:01"), [])
    db.add_frame(make_frame(2, "01:00"), [])
    db.add_frame(make_frame(3, "00:30"), [])
    assert [r["time"] for r in db.by_time("00:00", "01:00")] == ["00:01", "00:30"]
    db.close()


def test_t10_location_and_object_queries_case_insensitive():
    """T10: by_location and by_object ignore case and return the right rows"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1, "10:00", "Main Gate"), [DetectedObject(type="person")])
    db.add_frame(make_frame(2, "11:00", "Garage"),
                 [DetectedObject(type="truck", color="Blue", make="Ford F150")])
    assert len(db.by_location("main gate")) == 1
    assert len(db.by_location("GARAGE")) == 1
    assert len(db.by_object("TRUCK")) == 1
    details = db.get_objects_by_type("truck")
    assert details[0]["color"] == "Blue" and details[0]["make"] == "Ford F150"
    db.close()


def test_t13_empty_database_queries_return_empty():
    """T13: every query on an empty database returns [] or 0, no crash"""
    db = FrameDB(":memory:")
    assert db.frame_count() == 0 and db.object_count() == 0 and db.alert_count() == 0
    assert db.by_time("00:00", "23:59") == []
    assert db.by_object("truck") == []
    assert db.by_location("Garage") == []
    assert db.by_object_and_time("truck", "00:00", "23:59") == []
    assert db.get_alerts() == []
    assert db.get_objects_by_type("person") == []
    db.close()


def test_t14_frame_added_at_runtime_is_queryable_immediately():
    """T14: a frame added at runtime is returned by by_time and by_location at once"""
    db = FrameDB(":memory:")
    assert db.by_time("03:00", "04:00") == []
    db.add_frame(make_frame(1, "03:30", "Back Perimeter", "A person near the fence."),
                 [DetectedObject(type="person")])
    assert [r["frame_id"] for r in db.by_time("03:00", "04:00")] == [1]
    assert len(db.by_location("back perimeter")) == 1
    db.close()


def test_by_object_unknown_type_returns_empty():
    """by_object('helicopter') returns []"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1), [DetectedObject(type="truck")])
    assert db.by_object("helicopter") == []
    db.close()


def test_same_type_objects_in_one_frame_keep_both_rows():
    """Regression: two cars in one frame keep both rows; re-adding keeps the count"""
    db = FrameDB(":memory:")
    frame = make_frame(1, "14:00", "Parking Area", "A white sedan and a silver car.")
    objs = [DetectedObject(type="car", color="White"), DetectedObject(type="car", color="Silver")]
    db.add_frame(frame, objs)
    assert db.object_count() == 2
    db.add_frame(frame, objs)
    assert db.object_count() == 2
    assert db.frame_count() == 1
    assert len(db.by_object("car")) == 1          # the frame is returned once
    assert len(db.get_objects_by_type("car")) == 2
    db.close()


def test_old_objects_schema_is_migrated(tmp_path):
    """Regression: a database with the old objects key is upgraded and accepts same-type objects"""
    path = str(tmp_path / "old.db")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE objects(frame_id INTEGER NOT NULL, type TEXT NOT NULL, "
                "color TEXT, make TEXT, activity TEXT, PRIMARY KEY (frame_id, type))")
    con.commit()
    con.close()

    db = FrameDB(path)
    db.add_frame(make_frame(1), [DetectedObject(type="car"), DetectedObject(type="car")])
    assert db.object_count() == 2
    db.close()


def test_add_alert_is_idempotent_on_frame_and_rule():
    """add_alert twice with the same (frame_id, rule) leaves one row"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1, "00:01", "Main Gate"), [DetectedObject(type="person")])
    alert = Alert(frame_id=1, time="00:01", location="Main Gate", rule="R-A",
                  severity="HIGH", message="Person loitering at Main Gate, 00:01.")
    db.add_alert(alert)
    db.add_alert(alert)
    assert len(db.get_alerts()) == 1
    db.close()


def test_alert_filter_by_severity():
    """get_alerts('HIGH') returns only HIGH rows"""
    db = FrameDB(":memory:")
    for i in range(1, 4):
        db.add_frame(make_frame(i, f"0{i}:00", "Main Gate"), [DetectedObject(type="person")])
    for fid, rule, sev in [(1, "R-A", "HIGH"), (2, "R-B", "MEDIUM"), (3, "R-D", "HIGH")]:
        db.add_alert(Alert(frame_id=fid, time=f"0{fid}:00", location="Main Gate",
                           rule=rule, severity=sev, message=f"{sev} alert"))
    assert len(db.get_alerts("HIGH")) == 2
    assert len(db.get_alerts("MEDIUM")) == 1
    assert all(a["severity"] == "HIGH" for a in db.get_alerts("HIGH"))
    db.close()


def test_readding_frame_replaces_its_objects():
    """Re-adding a frame_id replaces the old frame row and its objects"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1, "10:00", "A"), [DetectedObject(type="person")])
    db.add_frame(make_frame(1, "11:00", "B"), [DetectedObject(type="truck")])
    assert db.frame_count() == 1
    assert db.get_objects_by_type("person") == []
    assert len(db.get_objects_by_type("truck")) == 1
    db.close()


def test_pending_index_count():
    """pending_count drops to 0 after mark_indexed"""
    db = FrameDB(":memory:")
    db.add_frame(make_frame(1), [DetectedObject(type="person")])
    assert db.pending_count() == 1
    db.mark_indexed(1)
    assert db.pending_count() == 0
    db.close()


# ---------------------------------------------------------------- T19 scale test

LOCATIONS = ["Main Gate", "Garage", "Front Yard", "Back Perimeter", "Parking Area", "Warehouse"]
DESCRIPTIONS = [
    "A person is standing near the Main Gate.",
    "A Blue Ford F150 pickup truck is parked at the Garage.",
    "A white van and a silver car are parked in the Parking Area.",
    "The yard is quiet and empty.",
    "A person is walking near the Warehouse.",
    "An unknown white sedan is near the Back Perimeter.",
]


def synthetic_frames(n):
    """Build n frames spread evenly over 24 hours, in time order."""
    frames = []
    for i in range(n):
        minutes = i * 1440 // n
        frames.append(Frame(
            frame_id=i + 1,
            time=f"{minutes // 60:02d}:{minutes % 60:02d}",
            minutes=minutes,
            location=LOCATIONS[i % len(LOCATIONS)],
            altitude_m=15.0 + i % 25,
            x=float(i % 100),
            y=float((i * 7) % 100),
            description=DESCRIPTIONS[i % len(DESCRIPTIONS)],
        ))
    return frames


@pytest.mark.slow
def test_t19_scale_5000_frames():
    """T19: 5,000 frames ingest in under 60 s and by_time / by_object queries run in under 1 s"""
    db = FrameDB(":memory:")
    engine = AlertEngine()
    frames = synthetic_frames(5000)

    start = time.perf_counter()
    alerts = 0
    for fr in frames:
        objs = extract_objects(fr.description)
        db.add_frame(fr, objs)
        alert = engine.process(fr, objs)
        if alert:
            db.add_alert(alert)
            alerts += 1
    ingest_s = time.perf_counter() - start

    q1 = time.perf_counter()
    by_time_rows = db.by_time("08:00", "09:00")
    by_time_ms = (time.perf_counter() - q1) * 1000

    q2 = time.perf_counter()
    truck_rows = db.by_object("truck")
    by_object_ms = (time.perf_counter() - q2) * 1000

    print(f"\nT19 frames={len(frames)} alerts={alerts} ingest_s={ingest_s:.2f} "
          f"by_time_ms={by_time_ms:.1f} by_object_ms={by_object_ms:.1f}")

    assert db.frame_count() == 5000
    assert len(by_time_rows) > 0 and len(truck_rows) > 0
    assert ingest_s < 60
    assert by_time_ms < 1000
    assert by_object_ms < 1000
    db.close()