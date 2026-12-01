import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from models import Frame, DetectedObject, Alert
from pipeline import load_frames, extract_objects


# --- Configuration ---
CONFIG = {
    "night_start": "21:00",
    "night_end": "05:00",
    "loiter_min_frames": 3,
    "loiter_window_minutes": 15,
    "dedupe_minutes": 10,
    "restricted_locations": ["Main Gate", "Back Perimeter", "Warehouse"],
    "return_gap_minutes": 30,
}


def time_to_minutes(t: str) -> int:
    """Convert HH:MM to minutes since midnight."""
    h, m = map(int, t.split(":"))
    return h * 60 + m


def is_night(time_str: str, night_start: str, night_end: str) -> bool:
    """Check if time falls in night window (handles midnight crossover)."""
    t = time_to_minutes(time_str)
    start = time_to_minutes(night_start)
    end = time_to_minutes(night_end)
    if start <= end:
        return start <= t < end
    # crosses midnight: 21:00-23:59 OR 00:00-05:00
    return t >= start or t < end


def vehicle_key(obj: DetectedObject) -> str:
    """Unique key for a vehicle: color + make, or color + type."""
    if obj.make:
        return f"{obj.color} {obj.make}" if obj.color else obj.make
    return f"{obj.color} {obj.type}" if obj.color else obj.type


def night_session_key(time_str: str, night_start: str = "21:00") -> int:
    """
    Compute night session key based on time.
    21:00-23:59 belongs to that day's night (returns day number from start).
    00:00-04:59 belongs to the previous day's night (returns day number - 1).
    Returns an integer that uniquely identifies each night session.
    """
    t = time_to_minutes(time_str)
    start = time_to_minutes(night_start)  # 21:00 = 1260
    if start <= t:  # 21:00-23:59: belongs to current day
        return t // 1440  # Day number from midnight
    else:  # 00:00-04:59: belongs to previous day
        return (t // 1440) - 1  # Previous day number


@dataclass
class AlertEngine:
    """
    Rule engine that processes frames in time order and raises alerts.
    Keeps sliding-window state for loitering and vehicle sightings.
    """
    config: Dict = field(default_factory=lambda: CONFIG)

    # State
    _person_sightings: Dict[str, List[int]] = field(default_factory=dict)  # location -> list of minutes
    _vehicle_sightings: Dict[str, List[int]] = field(default_factory=dict)  # vehicle_key -> list of minutes
    _last_alert: Dict[Tuple[str, str], int] = field(default_factory=dict)   # (rule, location) -> last alert time (minutes)
    _person_visits: Dict[str, List[int]] = field(default_factory=dict)      # location -> list of visit start times (night only, Main Gate)

    def _dedupe(self, rule: str, location: str, now: int) -> bool:
        """Return True if this rule+location was alerted within dedupe window."""
        key = (rule, location)
        last = self._last_alert.get(key, -9999)
        if now - last <= self.config["dedupe_minutes"]:  # <=: same rule+location muted when elapsed <= 10 min
            return True
        self._last_alert[key] = now
        return False

    def _add_person_sighting(self, location: str, now: int) -> None:
        """Record a person sighting at location, prune old entries."""
        window = self.config["loiter_window_minutes"]
        lst = self._person_sightings.setdefault(location, [])
        lst.append(now)
        # prune
        self._person_sightings[location] = [t for t in lst if now - t <= window]

    def _add_vehicle_sighting(self, key: str, now: int) -> None:
        """Record a vehicle sighting."""
        self._vehicle_sightings.setdefault(key, []).append(now)

    def _loiter_count(self, location: str, now: int) -> int:
        """Count person sightings at location within window."""
        window = self.config["loiter_window_minutes"]
        return sum(1 for t in self._person_sightings.get(location, []) if now - t <= window)

    def process(self, frame: Frame, objects: List[DetectedObject]) -> Optional[Alert]:
        """
        Evaluate all rules for this frame. Return highest-severity alert, or None.
        """
        now = frame.minutes
        is_night_time = is_night(frame.time, self.config["night_start"], self.config["night_end"])
        desc_lower = frame.description.lower()

        candidates: List[Alert] = []

        # --- R-F: Returning intruder at Main Gate at night (HIGH) ---
        # Track visits by person at Main Gate during night hours
        # A "visit" is a contiguous presence; new visit starts after gap >= return_gap_minutes
        # Night sessions: 21:00-23:59 belongs to that day's night; 00:00-04:59 belongs to previous day's night
        has_person = any(o.type == "person" for o in objects)
        if has_person and frame.location == "Main Gate" and is_night_time:
            # Get night session key to track visits per night session
            session_key = f"Main Gate_{night_session_key(frame.time, self.config['night_start'])}"
            visits = self._person_visits.setdefault(session_key, [])
            # If this is the first visit, or gap from last visit >= return_gap_minutes, it's a new visit
            is_new_visit = not visits or (now - visits[-1] >= self.config["return_gap_minutes"])
            if is_new_visit:
                visits.append(now)
            # Check if we have 2+ night visits in this session
            if len(visits) >= 2:
                if not self._dedupe("R-F", frame.location, now):
                    times_str = ", ".join(f"{t//60:02d}:{t%60:02d}" for t in visits)
                    candidates.append(Alert(
                        frame_id=frame.frame_id,
                        time=frame.time,
                        location=frame.location,
                        rule="R-F",
                        severity="HIGH",
                        message=f"Returning intruder at Main Gate: {len(visits)} night visits ({times_str})."
                    ))
            # Check if person returned from a DIFFERENT night session (cross-session return)
            # This fires when it's the first visit in current session but there were visits before
            elif is_new_visit:
                for other_key, other_visits in self._person_visits.items():
                    if other_key != session_key and other_visits:
                        # Person was in a different night session before - this is a return
                        if not self._dedupe("R-F", frame.location, now):
                            time_str = f"{other_visits[0]//60:02d}:{other_visits[0]%60:02d}"
                            candidates.append(Alert(
                                frame_id=frame.frame_id,
                                time=frame.time,
                                location=frame.location,
                                rule="R-F",
                                severity="HIGH",
                                message=f"Returning intruder at Main Gate from {time_str}: {len(visits)+len(other_visits)} total night visits."
                            ))
                        break

        # --- R-A: Person at Main Gate at night (HIGH) ---
        if has_person and frame.location == "Main Gate" and is_night_time:
            if not self._dedupe("R-A", frame.location, now):
                candidates.append(Alert(
                    frame_id=frame.frame_id,
                    time=frame.time,
                    location=frame.location,
                    rule="R-A",
                    severity="HIGH",
                    message=f"Person loitering at Main Gate, {frame.time}."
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
                    message=f"Gate open at night at {frame.location}, {frame.time}."
                ))

        # --- R-B: Person loitering at restricted location (MEDIUM) ---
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
                        message=f"Person loitering at {frame.location}, {frame.time}."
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
                    message=f"Unknown vehicle at night at {frame.location}, {frame.time}."
                ))

        # --- R-E: Repeat vehicle (LOW) ---
        vehicles = [o for o in objects if o.type != "person"]
        for v in vehicles:
            key = vehicle_key(v)
            self._add_vehicle_sighting(key, now)
            sightings = self._vehicle_sightings[key]
            if len(sightings) >= 2:
                if not self._dedupe("R-E", frame.location, now):
                    times_str = ", ".join(f"{t//60:02d}:{t%60:02d}" for t in sightings)
                    candidates.append(Alert(
                        frame_id=frame.frame_id,
                        time=frame.time,
                        location=frame.location,
                        rule="R-E",
                        severity="LOW",
                        message=f"Repeat visitor: {key} seen {len(sightings)} times today ({times_str})."
                    ))

        if not candidates:
            return None

        # Return highest severity (HIGH > MEDIUM > LOW)
        severity_order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
        candidates.sort(key=lambda a: severity_order[a.severity], reverse=True)
        return candidates[0]


# --- Demo ---
if __name__ == "__main__":
    frames = load_frames("data/sample_data.json")
    engine = AlertEngine()

    print("=== Alerts ===\n")
    for frame in frames:
        objects = extract_objects(frame.description)
        alert = engine.process(frame, objects)
        if alert:
            print(f"ALERT [{alert.severity}] {alert.rule}: {alert.message}")