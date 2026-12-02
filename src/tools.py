#!/usr/bin/env python3
"""
Tools: plain Python wrappers around existing code (database.py FrameDB,
semantic_index.py SemanticIndex, data/drone.db, Chroma index).
No LLM, no LangChain. Functions return plain strings easy to read.
If nothing matches, return "No matching records." Never raise on bad input.
"""

from pathlib import Path

from database import FrameDB
from semantic_index import SemanticIndex
from context import build_vehicle_name
import re


def search_by_object(obj: str) -> str:
    """
    Return one line per frame containing the given object type.

    Format: "12:00 Garage: <description>" one line per frame, in time order.
    Handles "truck", "van", "car", "person" and unknown words (case-insensitive).

    Args:
        obj: Object type to search for.

    Returns:
        Multi-line string of matching frames, or "No matching records." if none.
    """
    try:
        # Map common aliases to the types stored in the DB
        obj_lower = obj.lower().strip()
        type_filter = obj_lower  # LIKE query in database already lowercases

        base = Path(__file__).resolve().parent.parent
        db_path = base / "data" / "drone.db"
        db = FrameDB(str(db_path))

        rows = db.by_object(type_filter)

        db.close()

        if not rows:
            return "No matching records."

        lines = []
        for row in rows:
            time = row["time"]
            location = row["location"]
            desc = row["description"]
            lines.append(f"{time} {location}: {desc}")
        return "\n".join(lines)
    except Exception:
        return "No matching records."


def search_by_time(start: str, end: str) -> str:
    """
    Return one line per frame in the HH:MM range [start, end), in time order.

    Uses the frames table time filter. start inclusive, end exclusive.

    Args:
        start: Start time in HH:MM format (inclusive).
        end: End time in HH:MM format (exclusive).

    Returns:
        Multi-line string of matching frames in time order, or "No matching records." if none.
    """
    try:
        valid = r"([01]\d|2[0-3]):[0-5]\d"
        if not (re.fullmatch(valid, start) and re.fullmatch(valid, end)):
            return "No matching records."
        base = Path(__file__).resolve().parent.parent
        db_path = base / "data" / "drone.db"
        db = FrameDB(str(db_path))

        if start > end:   # window crosses midnight, e.g. 21:00 to 05:00
            rows = db.by_time(start, "99:99") + db.by_time("00:00", end)
        else:
            rows = db.by_time(start, end)

        db.close()

        if not rows:
            return "No matching records."

        lines = []
        for row in rows:
            time = row["time"]
            location = row["location"]
            desc = row["description"]
            lines.append(f"{time} {location}: {desc}")
        return "\n".join(lines)
    except Exception:
        return "No matching records."


def search_by_meaning(query: str, n: int = 5) -> str:
    """
    Return top n frames from Chroma semantic search.

    One line per result. Uses sentence-transformers all-MiniLM-L6-v2 with cosine distance.

    Args:
        query: Search query text.
        n: Number of results to return (default 5).

    Returns:
        Multi-line string of top n matching frames, or "No matching records." if none.
    """
    try:
        if not query or not query.strip():
            return "No matching records."

        base = Path(__file__).resolve().parent.parent
        chroma_path = base / "data" / "chroma"
        sem_idx = SemanticIndex(str(chroma_path), daypart_tag=True)

        results = sem_idx.semantic_search(query, k=n)

        sem_idx.client.close()

        if not results:
            return "No matching records."

        lines = []
        for r in results:
            time = r["metadata"]["time"]
            location = r["metadata"]["location"]
            doc = r["document"]
            # Extract time and location from the document text as fallback
            # Document format: "[night] Frame {frame_id} at {location}, {time}. ..."
            lines.append(f"{time} {location}: {doc[:80]}")
        return "\n".join(lines)
    except Exception:
        return "No matching records."


def get_alerts(severity: str | None = None) -> str:
    """
    Return one line per alert: "00:01 HIGH R-A: <message>".

    Optionally filter by severity (HIGH/MEDIUM/LOW). Ordered by time.

    Args:
        severity: Filter by severity level. None returns all alerts.

    Returns:
        Multi-line string of matching alerts, or "No matching records." if none.
    """
    try:
        base = Path(__file__).resolve().parent.parent
        db_path = base / "data" / "drone.db"
        db = FrameDB(str(db_path))

        rows = db.get_alerts(severity)

        db.close()

        if not rows:
            return "No matching records."

        lines = []
        for row in rows:
            time = row["time"]
            sev = row["severity"]
            rule = row["rule"]
            msg = row["message"]
            lines.append(f"{time} {sev} {rule}: {msg}")
        return "\n".join(lines)
    except Exception:
        return "No matching records."


def vehicle_report() -> str:
    """
    For each vehicle seen: type/color/make and every time seen.

    Returns a plain-text report listing each unique vehicle (by color+make or color+type
    or just type) and all the times it appeared in the frames table.

    Returns:
        Multi-line vehicle report, or "No matching records." if none found.
    """
    try:
        base = Path(__file__).resolve().parent.parent
        db_path = base / "data" / "drone.db"
        db = FrameDB(str(db_path))

        # Get vehicle objects with details using get_objects_by_type
        vehicle_types = ["truck", "van", "car"]
        # Group by descriptive name to aggregate sightings
        vehicle_data = {}  # descriptive_name -> {"times": set, "details": {}}

        for vtype in vehicle_types:
            rows = db.get_objects_by_type(vtype)
            for row in rows:
                # Build descriptive name from color, make, and type
                desc_name = build_vehicle_name(row)
                t = row["time"]
                if desc_name not in vehicle_data:
                    vehicle_data[desc_name] = {"times": set(), "details": row}
                vehicle_data[desc_name]["times"].add(t)

        db.close()

        if not vehicle_data:
            return "No matching records."

        lines = []
        for desc_name in sorted(vehicle_data.keys()):
            times = sorted(vehicle_data[desc_name]["times"])
            times_str = ", ".join(times)
            lines.append(f"{desc_name}: seen at {times_str}")

        return "\n".join(lines)
    except Exception:
        return "No matching records."


def summarize_day() -> str:
    """
    ONE sentence built in plain Python from data:
    number of frames, vehicles seen, number of alerts by severity,
    and the most serious alert with its time.

    Returns a single sentence summarizing the day's activity.

    Returns:
        A single sentence string, or "No matching records." if data is empty.
    """
    try:
        base = Path(__file__).resolve().parent.parent

        # Get frame count from DB
        db = FrameDB(str(base / "data" / "drone.db"))
        frame_count = db.frame_count()

        # Get alert counts by severity
        alert_rows = db.get_alerts()  # all alerts

        # Count alerts by severity
        high_count = sum(1 for r in alert_rows if r["severity"] == "HIGH")
        medium_count = sum(1 for r in alert_rows if r["severity"] == "MEDIUM")
        low_count = sum(1 for r in alert_rows if r["severity"] == "LOW")

        # Find the most serious alert (HIGH > MEDIUM > LOW)
        most_serious = None
        for row in alert_rows:
            sev = row["severity"]
            if most_serious is None:
                most_serious = row
            else:
                order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
                if order.get(sev, 0) > order.get(most_serious["severity"], 0):
                    most_serious = row

        # Count unique vehicle types from objects table
        vehicle_types = set()
        for vtype in ["truck", "van", "car"]:
            rows = db.by_object(vtype)
            if rows:
                vehicle_types.add(vtype)  # vtype is the key, not row["type"]

        # Also add "person" if there are person detections
        person_rows = db.by_object("person")
        if person_rows:
            vehicle_types.add("person")

        db.close()

        # Build the summary sentence
        if frame_count == 0 and not vehicle_types and high_count == 0 and medium_count == 0 and low_count == 0:
            return "No matching records."

        # Format alert counts
        alert_parts = []
        if high_count > 0:
            alert_parts.append(f"{high_count} HIGH")
        if medium_count > 0:
            alert_parts.append(f"{medium_count} MEDIUM")
        if low_count > 0:
            alert_parts.append(f"{low_count} LOW")

        alert_str = ", ".join(alert_parts) if alert_parts else "0 alerts"

        # Format vehicle types
        vtype_str = ", ".join(sorted(vehicle_types)) if vehicle_types else "no vehicles"

        # Most serious alert details
        if most_serious:
            ser_str = f"{most_serious['time']} {most_serious['rule']} ({most_serious['severity']})"
        else:
            ser_str = "no alerts"

        sentence = (
            f"Today: {frame_count} frames, {vtype_str}, "
            f"{alert_str}, most serious: {ser_str}."
        )
        return sentence
    except Exception:
        return "No matching records."


if __name__ == "__main__":
    # Demo / quick verification of all 6 functions
    base_dir = Path(__file__).resolve().parent.parent
    data_path = base_dir / "data" / "sample_data.json"

    if not data_path.exists():
        print(f"Sample data not found: {data_path}")
        print("Run main.py or database.py first to populate data/drone.db and Chroma index.")
    else:
        print("=== tools.py Demo ===\n")

        # 1. search_by_object
        print("1. search_by_object('person'):")
        print(search_by_object("person"))
        print()

        # 2. search_by_time
        print("2. search_by_time('00:00', '01:00'):")
        print(search_by_time("00:00", "01:00"))
        print()

        # 3. search_by_meaning
        print("3. search_by_meaning('suspicious activity'):")
        print(search_by_meaning("suspicious activity"))
        print()

        # 4. get_alerts
        print("4. get_alerts('HIGH'):")
        print(get_alerts("HIGH"))
        print()

        # 5. vehicle_report
        print("5. vehicle_report():")
        print(vehicle_report())
        print()

        # 6. summarize_day
        print("6. summarize_day():")
        print(summarize_day())
        print()

        print("=== End demo ===")