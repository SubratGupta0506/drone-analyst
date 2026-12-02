#!/usr/bin/env python3
"""
ContextMemory: session context for the drone security analyst.
Builds from the existing SQLite database and stores conversation history.
No LLM, no network.
"""
import re
from pathlib import Path
from typing import Dict, List

from database import FrameDB

SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def build_vehicle_name(obj_data: Dict) -> str:
    """Descriptive vehicle name from color, make and type.
    Examples: "Blue Ford F150 (truck)", "Silver car", "truck (color unknown)"
    """
    obj_type = obj_data.get("type", "vehicle")
    color = obj_data.get("color")
    make = obj_data.get("make")
    if color and make:
        return f"{color} {make} ({obj_type})"
    if color:
        return f"{color} {obj_type}"
    if make:
        return f"{make} ({obj_type})"
    return f"{obj_type} (color unknown)"


class ContextMemory:

    """
    Holds:
    - per-vehicle sighting times (keyed by descriptive name)
    - last seen time and location per object type
    - the alert list
    - conversation turns (last 6 in full, older ones compressed to a summary)
    """

    def __init__(self, db_path: str = None, chroma_path: str = None):
        base = Path(__file__).resolve().parent.parent
        self.db_path = db_path or str(base / "data" / "drone.db")
        self.chroma_path = chroma_path or str(base / "data" / "chroma")

        self.vehicle_counts: Dict[str, int] = {}
        self.vehicle_times: Dict[str, List[str]] = {}
        self.object_types: Dict[str, Dict[str, str]] = {}
        self.alerts: List[Dict[str, str]] = []
        self._turns: List[Dict[str, str]] = []
        self._older_summary: str = ""

    # ------------------------------------------------------------ build from database

    def build_from_db(self) -> None:
        """Read frames, objects and alerts from the database. Safe to call twice."""
        self.vehicle_counts = {}
        self.vehicle_times = {}
        self.object_types = {}
        self.alerts = []

        db = FrameDB(self.db_path)

        for vtype in ["truck", "van", "car"]:

            rows = db.get_objects_by_type(vtype)
            if not rows:
                continue
            for r in rows:
                self.vehicle_times.setdefault(build_vehicle_name(r), []).append(r["time"])
            latest = max(rows, key=lambda r: r["time"])
            self.object_types[vtype] = {
                "last_seen": latest["time"],
                "location": latest.get("location", "unknown"),
            }

        for name, times in self.vehicle_times.items():
            times.sort()
            self.vehicle_counts[name] = len(times)

        person_rows = db.by_object("person")
        if person_rows:
            latest = max(person_rows, key=lambda r: r["time"])
            self.object_types["person"] = {
                "last_seen": latest["time"],
                "location": latest["location"],
            }

        for row in db.get_alerts():
            self.alerts.append({
                "time": row["time"],
                "severity": row["severity"],
                "rule": row["rule"],
                "message": row["message"],
            })

        db.close()


    # ------------------------------------------------------------ conversation memory

    def add_turn(self, question: str, answer: str) -> None:
        """Keep the last 6 turns in full; compress older turns into one summary string."""
        self._turns.append({"question": question, "answer": answer})
        if len(self._turns) > 6:
            old = self._turns.pop(0)
            compressed = self._compress_turn(old)
            self._older_summary = (
                f"{self._older_summary} | {compressed}" if self._older_summary else compressed
            )

    @staticmethod
    def _compress_turn(turn: Dict[str, str]) -> str:
        """Plain-Python compression: keep a short question, up to 3 times, and severities."""
        q = turn.get("question", "")
        a = turn.get("answer", "")
        times = re.findall(r"\b\d{2}:\d{2}\b", q + " " + a)[:3]
        sevs = sorted(set(re.findall(r"\b(HIGH|MEDIUM|LOW)\b", q + " " + a)))
        parts = []
        if q:
            parts.append("Q: " + q[:60].replace("\n", " ").strip())
        if times:
            parts.append("times: " + ", ".join(times))
        if sevs:
            parts.append(", ".join(s.lower() for s in sevs))
        return "; ".join(parts)[:120] if parts else "turn"

    # ------------------------------------------------------------ text for the agent

    def _get_open_alerts(self) -> List[Dict[str, str]]:

        """Alerts sorted HIGH first, then MEDIUM, then LOW, then by time."""
        return sorted(
            self.alerts,
            key=lambda a: (SEVERITY_ORDER.get(a.get("severity", "LOW"), 2), a.get("time", "")),
        )

    def as_text(self, max_chars: int = 1500) -> str:
        """
        Compact context block. Always keeps day facts and ALL HIGH alerts.
        If too long, cuts in this order: LOW alerts, older-turn summary, MEDIUM alerts.
        """
        total = sum(self.vehicle_counts.values())
        vehicles = ", ".join(f"{k}: {v}" for k, v in sorted(self.vehicle_counts.items()))
        n = {s: sum(1 for a in self.alerts if a["severity"] == s) for s in SEVERITY_ORDER}
        facts = (f"Day facts: {total} vehicle events ({vehicles}); "
                 f"alerts: {n['HIGH']} HIGH, {n['MEDIUM']} MEDIUM, {n['LOW']} LOW")

        ordered = self._get_open_alerts()
        high = [a for a in ordered if a["severity"] == "HIGH"]
        medium = [a for a in ordered if a["severity"] == "MEDIUM"]
        low = [a for a in ordered if a["severity"] == "LOW"]

        def fmt(group):
            return "; ".join(f"{a['time']} {a['rule']}" for a in group)

        recent = " | ".join(
            "Q: {} | A: {}".format(
                t["question"][:60].replace("\n", " ").strip(),
                t["answer"][:80].replace("\n", " ").strip(),
            )
            for t in self._turns[-4:]
        )


        def assemble(with_low, with_older, with_medium):
            parts = [facts]
            if high:
                parts.append("HIGH: " + fmt(high))
            if medium and with_medium:
                parts.append("MEDIUM: " + fmt(medium))
            if low and with_low:
                parts.append("LOW: " + fmt(low))
            if self._older_summary and with_older:
                parts.append("Earlier: " + self._older_summary)
            if recent:
                parts.append("Recent: " + recent)
            text = " | ".join(parts)
            cut = (0 if with_low else len(low)) + (0 if with_medium else len(medium))
            if cut:
                text += f" (+{cut} more alerts not shown)"
            return text

        for flags in [(True, True, True), (False, True, True),
                      (False, False, True), (False, False, False)]:
            text = assemble(*flags)
            if len(text) <= max_chars:
                return text
        return text[: max_chars - 3] + "..."

    def reset(self) -> None:
        """Clear everything."""
        self.vehicle_counts = {}
        self.vehicle_times = {}
        self.object_types = {}
        self.alerts = []

        self._turns = []
        self._older_summary = ""


def main():
    """Demo: build from the database and print the context."""
    print("=== ContextMemory Demo ===\n")
    ctx = ContextMemory()
    ctx.build_from_db()
    ctx.add_turn("What vehicles were seen at night?", "A white car at 02:30.")
    ctx.add_turn("Any HIGH alerts?", "Yes, 00:01 at Main Gate.")

    output = ctx.as_text()
    print(output)
    print(f"\nTotal chars: {len(output)}")

    print("\n=== Object types seen ===")
    for t, d in sorted(ctx.object_types.items()):
        print(f"  {t}: last seen {d['last_seen']} at {d['location']}")

    print("\n=== Vehicle sightings ===")
    for name, times in sorted(ctx.vehicle_times.items()):
        print(f"  {name}: {len(times)} sightings at {', '.join(times)}")

    print("\n=== All alerts ===")
    for a in ctx._get_open_alerts():
        print(f"  {a['time']} {a['severity']} {a['rule']}: {a['message'][:70]}")


if __name__ == "__main__":
    main()