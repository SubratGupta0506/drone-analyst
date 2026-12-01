import json, re

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_ROOT / "data" / "sample_data.json"

with open(DATA_PATH, encoding="utf-8") as f:
    frames = json.load(f)

ids = [fr["frame_id"] for fr in frames]
assert len(ids) == len(set(ids)), "frame_id is not unique"

times = []
for fr in frames:
    assert re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", fr["time"]), f"bad time in frame {fr['frame_id']}"
    assert fr["description"].strip(), f"empty description in frame {fr['frame_id']}"
    times.append(fr["time"])
assert times == sorted(times), "frames are not in time order"

print(f"OK: {len(frames)} frames, times {times[0]} to {times[-1]}")
for word in ["F150", "gate", "sedan", "van", "open"]:
    n = sum(word.lower() in fr["description"].lower() for fr in frames)
    print(f"  '{word}' appears in {n} frames")