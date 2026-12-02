from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from models import Frame, DetectedObject, Alert
from pipeline import load_frames, extract_objects


# --- Configuration (all thresholds live here) ---
CONFIG = {
    "night_start": "21:00",          # start inclusive
    "night_end": "05:00",            # end exclusive
    "loiter_min_frames": 3,          # person frames needed for loitering
    "loiter_window_minutes": 15,     # ... within this many minutes
    "dedupe_minutes": 10,            # same rule + location muted for this long
    "restricted_locations": ["Main Gate", "Back Perimeter", "Warehouse"],
    "return_gap_minutes": 30,        # absence this long means a NEW visit (R-F)
}

SEVERITY_ORDER = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}

# Tie-break when several rules have the same severity (lower number wins)
RULE_PRIORITY = {"R-F": 0, "R-A": 1, "R-D": 2, "R-B": 3, "R-C": 4, "R-E": 5}

MINUTES_PER_DAY = 1440


def time_to_minutes(t: str) -> int:
    """Convert HH:MM to minutes since midnight."""
    h, m = map(int, t.split(":"))
    return h * 60 + m


def minutes_to_time(m: int) -> str:
    """Convert minutes since midnight to HH:MM."""
    return f"{m // 60:02d}:{m % 60:02d}"


def is_night(time_str: str, night_start: str, night_end: str) -> bool:
    """True if the time is in the night window (start inclusive, end exclusive).
    Handles windows that cross midnight, such as 21:00 to 05:00."""
    t = time_to_minutes(time_str)
    start = time_to_minutes(night_start)
    end = time_to_minutes(night_end)
    if start <= end:
        return start <= t < end
    return t >= start or t < end


def vehicle_key(obj: DetectedObject) -> str:
    """Key for a vehicle: color + make, or color + type."""
    if obj.make:
        return f"{obj.color} {obj.make}" if obj.color else obj.make
    return f"{obj.color} {obj.type}" if obj.color else obj.type


def night_session_key(time_str: str, night_start: str = "21:00") -> int:
    """Night-session id: 21:00-23:59 is session 0, 00:00-20:59 is session -1.
    NOT used by R-F in this version (R-F counts night-hour visits per day, by design).
    Kept for a future multi-day version that would need real dates."""
    return 0 if time_to_minutes(time_str) >= time_to_minutes(night_start) else -1


@dataclass
class AlertEngine:
    """
    Rule engine. Call process() once per frame, in time order.
    Keeps its own state: sliding windows for loitering, vehicle sightings,
    visit tracking for R-F, and the last time each rule fired.
    No LLM is involved: every alert comes from these rules.
    """
    config: Dict = field(default_factory=lambda: CONFIG)

    # State
    _person_sightings: Dict[str, List[int]] = field(default_factory=dict)   # location -> minutes (loiter window)
    _vehicle_sightings: Dict[str, List[int]] = field(default_factory=dict)  # vehicle_key -> minutes
    _last_alert: Dict[Tuple[str, str], int] = field(default_factory=dict)   # (rule, location) -> minutes
    _person_visits: Dict[str, List[int]] = field(default_factory=dict)      # location -> visit start minutes (night, R-F)
    _person_last_seen: Dict[str, int] = field(default_factory=dict)         # location -> last night sighting (R-F)

    # ------------------------------------------------------------------ helpers

    def _dedupe(self, rule: str, location: str, now: int) -> bool:
        """True if this rule+location already fired within the dedupe window
        (muted when elapsed <= dedupe_minutes). Otherwise records it and returns False."""
        key = (rule, location)
        last = self._last_alert.get(key, -9999)
        if now - last <= self.config["dedupe_minutes"]:
            return True
        self._last_alert[key] = now
        return False

    def _add_person_sighting(self, location: str, now: int) -> None:
        """Record a person sighting and prune entries outside the loiter window."""
        window = self.config["loiter_window_minutes"]
        lst = self._person_sightings.setdefault(location, [])
        lst.append(now)
        self._person_sightings[location] = [t for t in lst if now - t <= window]

    def _add_vehicle_sighting(self, key: str, now: int) -> None:
        self._vehicle_sightings.setdefault(key, []).append(now)

    def _loiter_count(self, location: str, now: int) -> int:
        """Person sightings at this location inside the loiter window."""
        window = self.config["loiter_window_minutes"]
        return sum(1 for t in self._person_sightings.get(location, []) if now - t <= window)

    # ------------------------------------------------------------------ rules

    def process(self, frame: Frame, objects: List[DetectedObject]) -> Optional[Alert]:
        """Evaluate every rule for this frame. Return the single highest-severity
        alert (ties broken by RULE_PRIORITY), or None."""
        now = frame.minutes
        is_night_time = is_night(frame.time, self.config["night_start"], self.config["night_end"])
        desc_lower = frame.description.lower()
        has_person = any(o.type == "person" for o in objects)

        candidates: List[Alert] = []

        # --- R-F: Returning person at Main Gate, night hours (HIGH) ---
        # Design choice: counts night-hour visits across the whole day, so a visit at
        # 00:01 and another at 21:00 are two visits. A visit is continuous presence;
        # a new visit starts after the person was absent for return_gap_minutes.
        if has_person and frame.location == "Main Gate" and is_night_time:
            visits = self._person_visits.setdefault(frame.location, [])
            last_seen = self._person_last_seen.get(frame.location)
            gap = (now - last_seen) % MINUTES_PER_DAY if last_seen is not None else None
            is_new_visit = gap is None or gap >= self.config["return_gap_minutes"]
            self._person_last_seen[frame.location] = now

            if is_new_visit:
                visits.append(now)
                if len(visits) >= 2 and not self._dedupe("R-F", frame.location, now):
                    times_str = ", ".join(minutes_to_time(t) for t in visits)
                    candidates.append(Alert(
                        frame_id=frame.frame_id,
                        time=frame.time,
                        location=frame.location,
                        rule="R-F",
                        severity="HIGH",
                        message=(f"Returning person at Main Gate: {len(visits)} "
                                 f"night-hour visits today ({times_str})."),
                    ))

        # --- R-A: Person at Main Gate at night (HIGH) ---
        if has_person and frame.location == "Main Gate" and is_night_time:
            if not self._dedupe("R-A", frame.location, now):
                candidates.append(Alert(
                    frame_id=frame.frame_id,
                    time=frame.time,
                    location=frame.location,
                    rule="R-A",
                    severity="HIGH",
                    message=f"Person loitering at Main Gate, {frame.time}.",
                ))

        # --- R-D: Gate open at night (HIGH) ---
        if "open" in desc_lower and "gate" in desc_lower and is_night_time:
            if not self._dedupe("R-D", frame.location, now):
                candidates.append(Alert(
                    frame_id=frame.frame_id,
                    time=frame.time,
                    location=frame.location,
                    rule="R-D",
                    severity="HIGH",
                    message=f"Gate open at night at {frame.location}, {frame.time}.",
                ))

        # --- R-B: Person loitering at a restricted location (MEDIUM) ---
        if has_person and frame.location in self.config["restricted_locations"]:
            self._add_person_sighting(frame.location, now)
            count = self._loiter_count(frame.location, now)
            if count >= self.config["loiter_min_frames"]:
                if not self._dedupe("R-B", frame.location, now):
                    candidates.append(Alert(
                        frame_id=frame.frame_id,
                        time=frame.time,
                        location=frame.location,
                        rule="R-B",
                        severity="MEDIUM",
                        message=f"Person loitering at {frame.location}, {frame.time}.",
                    ))

        # --- R-C: Unknown vehicle at night (MEDIUM) ---
        if "unknown" in desc_lower and any(o.type != "person" for o in objects) and is_night_time:
            if not self._dedupe("R-C", frame.location, now):
                candidates.append(Alert(
                    frame_id=frame.frame_id,
                    time=frame.time,
                    location=frame.location,
                    rule="R-C",
                    severity="MEDIUM",
                    message=f"Unknown vehicle at night at {frame.location}, {frame.time}.",
                ))

        # --- R-E: Repeat vehicle (LOW) ---
        for v in (o for o in objects if o.type != "person"):
            if not v.color and not v.make:
                continue 
            key = vehicle_key(v)
            self._add_vehicle_sighting(key, now)
            sightings = self._vehicle_sightings[key]
            if len(sightings) >= 2:
                if not self._dedupe("R-E", frame.location, now):
                    times_str = ", ".join(minutes_to_time(t) for t in sightings)
                    candidates.append(Alert(
                        frame_id=frame.frame_id,
                        time=frame.time,
                        location=frame.location,
                        rule="R-E",
                        severity="LOW",
                        message=f"Repeat visitor: {key} seen {len(sightings)} times today ({times_str}).",
                    ))

        if not candidates:
            return None

        # One alert per frame: highest severity, ties broken by rule priority
        candidates.sort(key=lambda a: (-SEVERITY_ORDER[a.severity], RULE_PRIORITY.get(a.rule, 99)))
        return candidates[0]


# --- Demo ---
if __name__ == "__main__":
    data_path = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"
    frames = load_frames(str(data_path))
    engine = AlertEngine()

    print("=== Alerts ===\n")
    for frame in frames:
        objects = extract_objects(frame.description)
        alert = engine.process(frame, objects)
        if alert:
            print(f"ALERT [{alert.severity}] {alert.rule}: {alert.message}")