#!/usr/bin/env python3
"""
ContextMemory: maintains session context for the drone security analyst.
Builds from existing SQLite database and Chroma index, stores conversation history.
No LLM, no network.
"""

from pathlib import Path
from typing import List, Dict

from database import FrameDB


def build_vehicle_name(obj_data: Dict) -> str:
    """
    Build a descriptive vehicle name from color, make, and type.
    Examples: "Blue Ford F150 (truck)", "Silver car", "truck (color unknown)"
    """
    obj_type = obj_data.get("type", "vehicle")
    color = obj_data.get("color")
    make = obj_data.get("make")

    # Build the name based on what info we have
    if color and make:
        # "Blue Ford F150 (truck)" - color + make + type in parens
        return f"{color} {make} ({obj_type})"
    elif color:
        # "Silver car" - color + type (type already describes it)
        return f"{color} {obj_type}"
    elif make:
        # "Silvercar" case shouldn't happen, but handle: make + type
        return f"{make} ({obj_type})"
    else:
        # No color, show type with color unknown
        return f"{obj_type} (color unknown)"


class ContextMemory:
    """
    Maintains session context including:
    - Per-vehicle sighting counts and times
    - Last seen time and location per object type
    - List of alerts (time, severity, rule, message)
    - Recent conversation turns (last 6, compressed if more)
    """

    def __init__(self, db_path: str = None, chroma_path: str = None):
        """Initialize with database paths. Uses default paths if not provided."""
        base = Path(__file__).resolve().parent.parent
        self.db_path = db_path or str(base / "data" / "drone.db")
        self.chroma_path = chroma_path or str(base / "data" / "chroma")

        # Vehicle data
        self.vehicle_counts: Dict[str, int] = {}  # type -> count
        self.vehicle_times: Dict[str, List[str]] = {}  # type -> list of times

        # Object types seen
        self.object_types: Dict[str, Dict[str, str]] = {}  # type -> {last_seen: time, location: loc}

        # Alerts
        self.alerts: List[Dict[str, str]] = []  # [{time, severity, rule, message}, ...]

        # Conversation turns
        self._turns: List[Dict[str, str]] = []  # [{question, answer}, ...]

        # Compressed older turns summary
        self._older_summary: str = ""

    def build_from_db(self) -> None:
        """
        Read frames, objects and alerts from the existing database and store:
        - Per-vehicle sighting counts and times
        - Last seen time and location per object type
        - List of alerts (time, severity, rule, message)
        """
        db = FrameDB(self.db_path)

        # Get vehicle sightings using get_objects_by_type to get color/make/location info
        vehicle_types = ["truck", "van", "car"]
        for vtype in vehicle_types:
            rows = db.get_objects_by_type(vtype)
            if rows:
                times = [r["time"] for r in rows]
                self.vehicle_counts[vtype] = len(rows)
                self.vehicle_times[vtype] = sorted(times)

        # Track last seen time and location per object type
        for vtype in vehicle_types:
            rows = db.get_objects_by_type(vtype)
            if rows:
                # Sort by time descending to get most recent
                sorted_rows = sorted(rows, key=lambda r: r["time"], reverse=True)
                if sorted_rows:
                    latest = sorted_rows[0]
                    self.object_types[vtype] = {
                        "last_seen": latest["time"],
                        "location": latest.get("location", "unknown")
                    }

        # For person, use by_object to get location info
        person_rows = db.by_object("person")
        if person_rows:
            sorted_rows = sorted(person_rows, key=lambda r: r["time"], reverse=True)
            if sorted_rows:
                latest = sorted_rows[0]
                self.object_types["person"] = {
                    "last_seen": latest["time"],
                    "location": latest["location"]
                }

        # Get alerts
        alert_rows = db.get_alerts()
        for row in alert_rows:
            self.alerts.append({
                "time": row["time"],
                "severity": row["severity"],
                "rule": row["rule"],
                "message": row["message"]
            })

        db.close()

    def add_turn(self, question: str, answer: str) -> None:
        """
        Add a conversation turn. Keep the last 6 turns in full.
        When more than 6, compress older turns into one summary string.
        Compression is plain Python: keep questions asked and key facts (times).
        """
        self._turns.append({"question": question, "answer": answer})

        if len(self._turns) > 6:
            # Compress one turn
            old_turn = self._turns.pop(0)
            compressed = self._compress_turn(old_turn)
            if self._older_summary:
                self._older_summary += " | " + compressed
            else:
                self._older_summary = compressed

    def _compress_turn(self, turn: Dict[str, str]) -> str:
        """
        Compress a turn into a short summary.
        Plain Python approach: extract key elements like times from the question/answer.
        """
        q = turn.get("question", "")
        a = turn.get("answer", "")

        # Extract times (HH:MM patterns) from the turn
        import re
        times = re.findall(r'\b\d{2}:\d{2}\b', q + " " + a)
        times_str = ", ".join(times[:3])  # Keep up to 3 times

        # Extract severity mentions
        severities = re.findall(r'\b(HIGH|MEDIUM|LOW)\b', q + " " + a)
        severities_str = ", ".join(set(severities))

        # Build compressed summary
        parts = []
        if q:
            # Shorten question
            q_short = q[:80].replace("\n", " ").strip()
            parts.append(f"Q: {q_short}")
        if times_str:
            parts.append(f"times: {times_str}")
        if severities_str:
            parts.append(severities_str.lower())

        return "; ".join(parts)[:100] if parts else "turn"

    def _get_open_alerts(self) -> List[Dict[str, str]]:
        """
        Get alerts sorted by severity (HIGH first, then MEDIUM, then LOW) and by time.
        All alerts are open for this demo.
        """
        severity_order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        return sorted(
            self.alerts,
            key=lambda a: (severity_order.get(a.get("severity", "LOW"), 2), a.get("time", ""))
        )

    def as_text(self, max_chars: int = 1500) -> str:
        """
        Return a compact text block with:
        - day facts, open alerts, vehicle counts, the older-turns summary, and the recent turns.
        Never exceed max_chars (cut the oldest parts first).
        LOW alerts are cut first, then older turns, then MEDIUM alerts.
        Include ALL HIGH alerts in the open alerts section.
        """
        # Build day facts summary
        # Total objects seen = sum of vehicle sightings (cars, trucks, vans)
        total_objects = sum(self.vehicle_counts.values()) if self.vehicle_counts else 0
        vehicle_list = ", ".join(f"{k}: {v}" for k, v in sorted(self.vehicle_counts.items()))

        # Alert counts by severity
        high_count = sum(1 for a in self.alerts if a["severity"] == "HIGH")
        medium_count = sum(1 for a in self.alerts if a["severity"] == "MEDIUM")
        low_count = sum(1 for a in self.alerts if a["severity"] == "LOW")
        alert_summary = f"{high_count} HIGH, {medium_count} MEDIUM, {low_count} LOW"

        # Build recent turns text
        recent_turns_text = ""
        for turn in self._turns[-4:]:  # Last 4 full turns
            q = turn.get("question", "")[:60].replace("\n", " ").strip()
            a = turn.get("answer", "")[:80].replace("\n", " ").strip()
            recent_turns_text += f"Q: {q} | A: {a} | "

        # Get sorted alerts: HIGH first, then MEDIUM, then LOW
        open_alerts = self._get_open_alerts()

        # Build text incrementally, cutting from the end if needed
        day_facts = f"Day facts: {total_objects} vehicle events, {vehicle_list}, alerts: {alert_summary}"

        # Build alerts text with ALL HIGH alerts, then MEDIUM, then LOW
        high_alerts = [a for a in open_alerts if a["severity"] == "HIGH"]
        medium_alerts = [a for a in open_alerts if a["severity"] == "MEDIUM"]
        low_alerts = [a for a in open_alerts if a["severity"] == "LOW"]

        # Start building parts
        parts = [day_facts]

        # Add all HIGH alerts
        if high_alerts:
            high_text = "; ".join(
                f"{a['time']} {a['severity']} {a['rule']}" for a in high_alerts
            )
            parts.append(f"HIGH: {high_text}")

        # Add MEDIUM alerts (will cut if needed)
        if medium_alerts:
            medium_text = "; ".join(
                f"{a['time']} {a['severity']} {a['rule']}" for a in medium_alerts
            )
            parts.append(f"MEDIUM: {medium_text}")

        # Add low alerts text (will cut if needed)
        if low_alerts:
            low_text = "; ".join(
                f"{a['time']} {a['severity']} {a['rule']}" for a in low_alerts
            )
            parts.append(f"LOW: {low_text}")

        # Older turns summary
        if self._older_summary:
            parts.append(f"Earlier: {self._older_summary}")

        # Recent turns
        if recent_turns_text:
            parts.append(f"Recent: {recent_turns_text.rstrip(' | ')}")

        # Join parts and check length
        text = " | ".join(parts)

        # If text exceeds max_chars, cut from the end: LOW alerts first, then older turns, then MEDIUM
        if len(text) > max_chars:
            # Calculate how much we need to cut
            excess = len(text) - max_chars + 3  # +3 for "..."

            # Try cutting LOW alerts first
            low_alerts_text = ""
            low_count = 0
            if low_alerts:
                low_alerts_text = "; ".join(
                    f"{a['time']} {a['severity']} {a['rule']}" for a in low_alerts
                )
                low_count = len(low_alerts)
                # Remove LOW section
                parts.remove(f"LOW: {low_alerts_text}")

            text = " | ".join(parts)

            # If still too long, cut older turns
            if len(text) > max_chars and self._older_summary:
                # Remove older turns
                parts = [p for p in parts if not p.startswith("Earlier:")]
                text = " | ".join(parts)

            # If still too long, cut MEDIUM alerts
            if len(text) > max_chars and medium_alerts:
                medium_text = "; ".join(
                    f"{a['time']} {a['severity']} {a['rule']}" for a in medium_alerts
                )
                parts.remove(f"MEDIUM: {medium_text}")
                text = " | ".join(parts)

            # Add truncation indicator
            if len(text) > max_chars:
                text = text[:max_chars - 3] + "..."
            elif low_count > 0:
                # Add (+N more) indicator for cut LOW alerts
                text = text + f" (+{low_count} more)"

        return text

    def reset(self) -> None:
        """Reset all stored data."""
        self.vehicle_counts = {}
        self.vehicle_times = {}
        self.object_types = {}
        self.alerts = []
        self._turns = []
        self._older_summary = ""


def main():
    """Demo: build from database and print as_text()."""
    print("=== ContextMemory Demo ===\n")

    ctx = ContextMemory()
    ctx.build_from_db()

    # Add some sample turns
    ctx.add_turn("What vehicles were seen at night?", "Truck, car, and van were seen at various times.")
    ctx.add_turn("Any HIGH alerts?", "Yes, there was a person loitering at Main Gate at 00:01.")
    ctx.add_turn("Summarize the day.", "")
    ctx.add_turn("Show all alerts.", "4 HIGH, 2 MEDIUM, 3 LOW alerts total.")
    ctx.add_turn("What about R-B alerts?", "There was an R-B MEDIUM alert at 00:11.")
    ctx.add_turn("Last question about the day?", "The day summary was provided above.")
    ctx.add_turn("Additional info needed?", "No, we have enough context.")

    output = ctx.as_text(max_chars=1500)
    print(output)
    print(f"\nTotal chars: {len(output)}")

    print("\n=== Object types seen ===")
    for obj_type, data in sorted(ctx.object_types.items()):
        print(f"  {obj_type}: last seen {data['last_seen']} at {data['location']}")

    print("\n=== Vehicle sightings ===")
    for vtype, times in sorted(ctx.vehicle_times.items()):
        print(f"  {vtype}: {len(times)} sightings at {', '.join(times[:5])}")

    print("\n=== All alerts ===")
    for alert in ctx.alerts:
        print(f"  {alert['time']} {alert['severity']} {alert['rule']}: {alert['message'][:50]}")

    print("\n=== After reset ===")
    ctx.reset()
    print(f"Vehicle counts: {ctx.vehicle_counts}")
    print(f"Alerts: {ctx.alerts}")
    print(f"Turns: {ctx._turns}")


if __name__ == "__main__":
    main()