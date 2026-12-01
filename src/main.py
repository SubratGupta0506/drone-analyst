#!/usr/bin/env python3
"""
Main entry point for the Drone Security Analyst prototype.
Loads frames, runs object extraction and alert evaluation, prints logs and alerts.
"""
from pathlib import Path
from collections import Counter

from pipeline import load_frames, extract_objects, format_log
from alerts import AlertEngine


def main():
    # Resolve data path relative to this file (works from any folder)
    base_dir = Path(__file__).resolve().parent.parent
    data_path = base_dir / "data" / "sample_data.json"

    if not data_path.exists():
        print(f"Data file not found: {data_path}")
        return 1

    frames = load_frames(str(data_path))
    engine = AlertEngine()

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

    print(f"\n=== Summary ===")
    print(f"Frames processed: {len(frames)}")
    print(f"Total alerts: {total_alerts}")
    for severity in ["HIGH", "MEDIUM", "LOW"]:
        count = alert_counts.get(severity, 0)
        if count:
            print(f"  {severity}: {count}")

    return 0


if __name__ == "__main__":
    exit(main())