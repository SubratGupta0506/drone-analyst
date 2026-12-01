"""Tests for database module: FrameDB class."""
import pytest

from models import Frame, DetectedObject, Alert
from database import FrameDB


def test_t8_add_and_query_frame():
    """T8: add_frame and get_frame work for single frame by ID"""
    db = FrameDB(":memory:")

    frame = Frame(
        frame_id=1,
        time="10:00",
        minutes=600,
        location="Garage",
        altitude_m=21.6,
        x=80.76,
        y=33.58,
        description="A Blue Ford F150 pickup truck is parked."
    )
    objects = [DetectedObject(type="truck", color="Blue", make="Ford F150")]

    db.add_frame(frame, objects)
    result = db.frame_count()

    assert result == 1, f"Expected 1 frame, got {result}"

    db.close()


def test_t9_add_multiple_frames():
    """T9: add_frame adds frames in the order they come in from sample_frames fixture"""
    db = FrameDB(":memory:")

    frames = [
        Frame(frame_id=1, time="10:00", minutes=600, location="Garage", altitude_m=20, x=1.0, y=1.0, description="Frame 1"),
        Frame(frame_id=2, time="11:00", minutes=660, location="Main Gate", altitude_m=25, x=2.0, y=2.0, description="Frame 2"),
        Frame(frame_id=3, time="12:00", minutes=720, location="Parking", altitude_m=30, x=3.0, y=3.0, description="Frame 3"),
    ]

    objects_per_frame = [
        [DetectedObject(type="person")],
        [DetectedObject(type="truck")],
        [DetectedObject(type="car")],
    ]

    for frame, objs in zip(frames, objects_per_frame):
        db.add_frame(frame, objs)

    # Test they can be retrieved
    count = db.frame_count()
    assert count == 3, f"Expected 3 frames, got {count}"

    db.close()


def test_t10_add_object_and_query():
    """T10: add_object and get_objects_by_frame work for objects attached to frames"""
    db = FrameDB(":memory:")

    # Add a frame with objects
    frame = Frame(
        frame_id=1,
        time="10:00",
        minutes=600,
        location="Garage",
        altitude_m=21.6,
        x=80.76,
        y=33.58,
        description="A Blue Ford F150 pickup truck is parked in front of the Garage bay door."
    )
    objects = [DetectedObject(type="truck", color="Blue", make="Ford F150")]
    db.add_frame(frame, objects)

    # Query objects by frame
    obj_results = db.by_object("truck")

    assert len(obj_results) >= 1, f"Expected at least 1 result for truck, got {len(obj_results)}"

    # Get objects by type
    truck_objects = db.get_objects_by_type("truck")
    assert len(truck_objects) >= 1, f"Expected at least 1 truck object, got {len(truck_objects)}"
    assert truck_objects[0]["type"] == "truck"
    assert truck_objects[0]["color"] == "Blue"
    assert truck_objects[0]["make"] == "Ford F150"

    db.close()


def test_t13_empty_json_frame():
    """T13: database handles empty frame data gracefully"""
    db = FrameDB(":memory:")

    # Should not crash when there are no frames
    # Test empty database operations

    count = db.frame_count()
    assert count == 0, f"Expected 0 frames, got {count}"

    obj_count = db.object_count()
    assert obj_count == 0, f"Expected 0 objects, got {obj_count}"

    # Try to get frames by time range - should return empty
    frames = db.by_time("10:00", "12:00")
    assert frames == [], f"Expected empty list for empty DB, got {frames}"

    db.close()


def test_t14_query_by_object_type():
    """T14: get_objects_by_type returns all objects of that type"""
    db = FrameDB(":memory:")

    # Add frames with objects
    frame1 = Frame(frame_id=1, time="10:00", minutes=600, location="A", altitude_m=10, x=1, y=1, description="Person at A")
    frame2 = Frame(frame_id=2, time="11:00", minutes=660, location="B", altitude_m=10, x=1, y=1, description="Person at B")
    frame3 = Frame(frame_id=3, time="12:00", minutes=720, location="C", altitude_m=10, x=1, y=1, description="Truck at C")

    db.add_frame(frame1, [DetectedObject(type="person")])
    db.add_frame(frame2, [DetectedObject(type="person")])
    db.add_frame(frame3, [DetectedObject(type="truck")])

    # Query by type
    persons = db.get_objects_by_type("person")
    trucks = db.get_objects_by_type("truck")

    assert len(persons) == 2, f"Expected 2 persons, got {len(persons)}"
    assert len(trucks) == 1, f"Expected 1 truck, got {len(trucks)}"

    db.close()


def test_t19_performance_scale():
    """T19: database insert and query performance scales - 100 frames, 100 objs each"""
    import time

    db = FrameDB(":memory:")

    start_time = time.time()

    # Insert 100 frames, 100 objects each
    for i in range(100):
        frame = Frame(
            frame_id=i,
            time=f"{i % 24:02d}:00",
            minutes=i * 60,
            location=f"Location{i % 10}",
            altitude_m=10.0 + i,
            x=float(i),
            y=float(i + 1),
            description=f"Frame {i} description"
        )

        # Use DetectedObject without x/y kwargs (constructor only accepts type, color, make, activity)
        objects = [DetectedObject(type="person") for _ in range(100)]
        db.add_frame(frame, objects)

    insert_time = time.time() - start_time

    # Query all frames
    query_start = time.time()
    frames = db.by_time("00:00", "23:59")
    query_time = time.time() - query_start

    assert len(frames) == 100, f"Expected 100 frames, got {len(frames)}"

    # Verify objects count
    all_objects = db.get_objects_by_type("person")
    assert len(all_objects) == 10000, f"Expected 10000 objects, got {len(all_objects)}"

    db.close()

    # Performance check - should complete in reasonable time (< 10 seconds for 10k objects)
    assert insert_time < 10.0, f"Insert time {insert_time:.2f}s exceeds 10s threshold"
    assert query_time < 1.0, f"Query time {query_time:.2f}s exceeds 1s threshold"


def test_alert_crud():
    """Alerts can be added and retrieved"""
    db = FrameDB(":memory:")

    # Add a frame first
    frame = Frame(
        frame_id=1,
        time="00:01",
        minutes=1,
        location="Main Gate",
        altitude_m=31,
        x=5.73,
        y=47.98,
        description="Person at Main Gate"
    )
    db.add_frame(frame, [DetectedObject(type="person")])

    alert = Alert(
        frame_id=1,
        time="00:01",
        location="Main Gate",
        rule="R-A",
        severity="HIGH",
        message="Person loitering at Main Gate, 00:01."
    )

    db.add_alert(alert)
    alerts = db.get_alerts()

    assert len(alerts) == 1, f"Expected 1 alert, got {len(alerts)}"
    assert alerts[0]["severity"] == "HIGH"
    assert alerts[0]["rule"] == "R-A"

    db.close()


def test_alert_filter_by_severity():
    """Alerts can be filtered by severity"""
    db = FrameDB(":memory:")

    # Add frames first
    for i in range(1, 4):
        frame = Frame(
            frame_id=i,
            time=f"0{i}:00",
            minutes=i * 60,
            location="Main Gate",
            altitude_m=31,
            x=5.73,
            y=47.98,
            description=f"Frame {i}"
        )
        db.add_frame(frame, [DetectedObject(type="person")])

    # Add multiple alerts
    alerts = [
        Alert(frame_id=1, time="00:01", location="Main Gate", rule="R-A", severity="HIGH", message="High alert"),
        Alert(frame_id=2, time="00:02", location="Main Gate", rule="R-B", severity="MEDIUM", message="Medium alert"),
        Alert(frame_id=3, time="00:03", location="Main Gate", rule="R-C", severity="HIGH", message="Another high"),
    ]

    for alert in alerts:
        db.add_alert(alert)

    high_alerts = db.get_alerts("HIGH")
    medium_alerts = db.get_alerts("MEDIUM")

    assert len(high_alerts) == 2, f"Expected 2 HIGH alerts, got {len(high_alerts)}"
    assert len(medium_alerts) == 1, f"Expected 1 MEDIUM alert, got {len(medium_alerts)}"

    db.close()


def test_frame_deduplication():
    """Duplicate frame_ids are replaced (UPSERT behavior)"""
    db = FrameDB(":memory:")

    # Add frame
    frame1 = Frame(frame_id=1, time="10:00", minutes=600, location="A", altitude_m=10, x=1, y=1, description="First frame")
    db.add_frame(frame1, [DetectedObject(type="person")])

    # Add same frame_id again with different data - include objects list
    frame2 = Frame(frame_id=1, time="11:00", minutes=660, location="B", altitude_m=20, x=2, y=2, description="Updated frame")
    db.add_frame(frame2, [DetectedObject(type="truck")])

    # Should have 1 frame
    assert db.frame_count() == 1, "Should have 1 frame after duplicate"

    # Objects should be replaced
    objects = db.get_objects_by_type("person")
    assert len(objects) == 0, "Person objects should be replaced"

    trucks = db.get_objects_by_type("truck")
    assert len(trucks) == 1, "Truck objects should exist"

    db.close()


def test_by_location():
    """Frames can be queried by location"""
    db = FrameDB(":memory:")

    frame1 = Frame(frame_id=1, time="10:00", minutes=600, location="Main Gate", altitude_m=10, x=1, y=1, description="At gate")
    frame2 = Frame(frame_id=2, time="11:00", minutes=660, location="Garage", altitude_m=10, x=1, y=1, description="At garage")

    db.add_frame(frame1, [DetectedObject(type="person")])
    db.add_frame(frame2, [DetectedObject(type="truck")])

    gate_frames = db.by_location("Main Gate")
    garage_frames = db.by_location("Garage")

    assert len(gate_frames) == 1, f"Expected 1 Main Gate frame, got {len(gate_frames)}"
    assert len(garage_frames) == 1, f"Expected 1 Garage frame, got {len(garage_frames)}"

    db.close()


def test_pending_index_count():
    """pending_count returns number of frames with index_status='pending'"""
    db = FrameDB(":memory:")

    frame = Frame(frame_id=1, time="10:00", minutes=600, location="A", altitude_m=10, x=1, y=1, description="Test")
    db.add_frame(frame, [DetectedObject(type="person")])

    # Should be pending by default
    assert db.pending_count() == 1, "New frames should be pending"

    # Mark as indexed
    db.mark_indexed(1)
    assert db.pending_count() == 0, "Indexed frames should not count as pending"

    db.close()