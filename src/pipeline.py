import json
import re
import logging
from pathlib import Path
from typing import List

from models import Frame, DetectedObject

log = logging.getLogger(__name__)


# --- Regex patterns for object extraction ---
PERSON_WORDS = re.compile(r"\b(person|man|woman|individual)\b", re.I)
PERSON_ACTIVITY = re.compile(r"\b(standing|pacing|loitering|walking|waiting)\b", re.I)
VEHICLE_PATTERNS = [
    (re.compile(r"\b(f150)\b", re.I), "truck", "Ford F150"),
    (re.compile(r"\b(pickup\s+truck)\b", re.I), "truck", None),
    (re.compile(r"\b(truck)\b", re.I), "truck", None),
    (re.compile(r"\b(van)\b", re.I), "van", None),
    (re.compile(r"\b(sedan)\b", re.I), "car", None),
    (re.compile(r"\b(car)\b", re.I), "car", None),
]
COLOR_PATTERN = re.compile(r"\b(blue|white|red|black|silver|grey)\b", re.I)
VEHICLE_ACTIVITY = re.compile(r"\b(parked|entering|leaving|open)\b", re.I)


def load_frames(path: str) -> List[Frame]:
    """
    Load frames from JSON file.
    - Skips frames with missing/invalid time or empty description (logs warning)
    - Drops duplicate frame_ids (keeps first)
    - Returns frames sorted by time
    """
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)

    seen_ids = set()
    valid_frames = []

    for item in raw:
        fid = item.get("frame_id")
        if fid in seen_ids:
            log.warning(f"Duplicate frame_id {fid}, skipping")
            continue
        seen_ids.add(fid)

        # Validate time
        time_str = item.get("time", "")
        if not time_str or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time_str):
            log.warning(f"Frame {fid}: invalid or missing time '{time_str}', skipping")
            continue

        # Validate description
        desc = item.get("description", "").strip()
        if not desc:
            log.warning(f"Frame {fid}: empty description, skipping")
            continue

        # Convert time to minutes since midnight for sorting
        h, m = map(int, time_str.split(":"))
        minutes = h * 60 + m

        pos = item.get("position", {})
        frame = Frame(
            frame_id=fid,
            time=time_str,
            minutes=minutes,
            location=item.get("location", ""),
            altitude_m=item.get("altitude_m", 0.0),
            x=pos.get("x", 0.0),
            y=pos.get("y", 0.0),
            description=desc,
        )
        valid_frames.append(frame)

    # Sort by time (minutes since midnight)
    valid_frames.sort(key=lambda f: f.minutes)
    return valid_frames


def extract_objects(description: str) -> List[DetectedObject]:
    """
    Extract objects from a frame description.
    Detects: person, vehicles (truck/van/car/sedan), colors, Ford F150 make, activities.
    Finds ALL vehicle matches in the description, avoiding duplicates.
    """
    objects = []
    desc_lower = description.lower()

    # --- Person detection ---
    if PERSON_WORDS.search(desc_lower):
        act_match = PERSON_ACTIVITY.search(desc_lower)
        activity = act_match.group(1) if act_match else None
        objects.append(DetectedObject(type="person", activity=activity))

    # --- Vehicle detection: find ALL matches, avoid duplicates ---
    # Track matched spans: (start, end, vehicle_type)
    # Skip if overlaps OR same vehicle type sits right next to it (within 20 chars)
    matched = []  # (start, end, vehicle_type)

    for pattern, vtype, make in VEHICLE_PATTERNS:
        for match in pattern.finditer(desc_lower):
            s, e = match.span()
            # Skip if overlaps, or same vehicle type adjacent (e.g., "Ford F150 pickup truck")
            if any(
                not (e <= ms or s >= me) or (vt == vtype and min(abs(s - me), abs(ms - e)) <= 20)
                for ms, me, vt in matched
            ):
                continue
            matched.append((s, e, vtype))

            # Color: find closest color BEFORE the vehicle word (within 25 chars)
            before = desc_lower[max(0, s - 25):s]
            colors = COLOR_PATTERN.findall(before)
            color = colors[-1] if colors else None

            # Activity: vehicle-specific activities
            after = desc_lower[e:min(len(desc_lower), e + 25)]
            act_match = VEHICLE_ACTIVITY.search(after)
            activity = act_match.group(1) if act_match else None

            vehicle_make = make if make else None

            objects.append(DetectedObject(
                type=vtype,
                color=color.capitalize() if color else None,
                make=vehicle_make,
                activity=activity
            ))

    return objects


def format_log(frame: Frame, objects: List[DetectedObject]) -> str:
    """
    Format a log line for a frame.
    Examples:
      "Blue Ford F150 spotted at Garage, 12:00."
      "Person pacing at Main Gate, 00:06."
      "Nothing unusual at Garage, 03:00."
    """
    if not objects:
        return f"Nothing unusual at {frame.location}, {frame.time}."

    # If there's a person, prioritize person in log (they're more security-relevant)
    person_objs = [o for o in objects if o.type == "person"]
    vehicle_objs = [o for o in objects if o.type != "person"]

    parts = []
    if person_objs:
        p = person_objs[0]
        activity_str = f" {p.activity}" if p.activity else ""
        parts.append(f"Person{activity_str}")

    for v in vehicle_objs:
        v_parts = []
        if v.color:
            v_parts.append(v.color)
        if v.make:
            v_parts.append(v.make)
        else:
            v_parts.append(v.type.capitalize())
        vehicle_str = " ".join(v_parts)
        # Default to "spotted" if no activity, to match assignment sample
        activity_str = f" {v.activity}" if v.activity else " spotted"
        parts.append(f"{vehicle_str}{activity_str}")

    return f"{', '.join(parts)} at {frame.location}, {frame.time}."


# --- Demo ---
if __name__ == "__main__":
    import sys
    data_path = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"
    if not data_path.exists():
        print(f"File not found: {data_path}")
        sys.exit(1)

    frames = load_frames(str(data_path))
    print(f"Loaded {len(frames)} valid frames\n")

    for frame in frames:
        objects = extract_objects(frame.description)
        log_line = format_log(frame, objects)
        print(log_line)