#!/usr/bin/env python3
"""
Main entry point for the Drone Security Analyst prototype.
Loads frames, runs object extraction and alert evaluation, prints logs and alerts.
Indexes frames into SQLite and ChromaDB.
"""
from pathlib import Path
from collections import Counter

from pipeline import load_frames, extract_objects, format_log
from alerts import AlertEngine
from database import FrameDB
from semantic_index import SemanticIndex

# DAYPART_TAG: True if tagged index returns >= night frames in top-5 vs plain
# plain=3/5, tagged=4/5 -> True
DAYPART_TAG = True


def main():
    # Resolve data path relative to this file (works from any folder)
    base_dir = Path(__file__).resolve().parent.parent
    data_path = base_dir / "data" / "sample_data.json"
    db_path = base_dir / "data" / "drone.db"
    chroma_path = base_dir / "data" / "chroma"

    if not data_path.exists():
        print(f"Data file not found: {data_path}")
        return 1

    frames = load_frames(str(data_path))
    engine = AlertEngine()

    # Initialize DB and semantic index
    db = FrameDB(str(db_path))
    sem_idx = SemanticIndex(str(chroma_path), daypart_tag=DAYPART_TAG)

    # Clear alerts, objects, and reset frame index_status at start of each run
    # This ensures alerts removed by rule changes don't survive
    db.clear_alerts_objects()

    alert_counts = Counter()
    total_alerts = 0

    print(f"=== Processing {len(frames)} frames ===\n")

    for frame in frames:
        objects = extract_objects(frame.description)
        log_line = format_log(frame, objects)
        print(log_line)

        alert = engine.process(frame, objects)
        if alert:
            print(f"ALERT [{alert.severity}]: {alert.message}")
            alert_counts[alert.severity] += 1
            total_alerts += 1
            db.add_alert(alert)

        # Index frame and objects
        db.add_frame(frame, objects)
        sem_idx.add_frame(frame, objects)
        db.mark_indexed(frame.frame_id)

    print(f"\n=== Summary ===")
    print(f"Frames processed: {len(frames)}")
    print(f"Total alerts: {total_alerts}")
    for severity in ["HIGH", "MEDIUM", "LOW"]:
        count = alert_counts.get(severity, 0)
        if count:
            print(f"  {severity}: {count}")

    # Index check
    print(f"\n=== Index Check ===")
    print(f"  frames table:    {db.frame_count()} rows")
    print(f"  objects table:   {db.object_count()} rows")
    print(f"  alerts table:    {db.alert_count()} rows")
    print(f"  chroma count:    {sem_idx.count()} frames")
    print(f"  pending index:   {db.pending_count()} frames")

    db.close()
    sem_idx.client.close()

    return 0


if __name__ == "__main__":
    exit(main())