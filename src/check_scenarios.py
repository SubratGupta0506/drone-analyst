import json
from pathlib import Path

path = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"
frames = json.load(open(path, encoding="utf-8"))

def show(title, test):
    print(f"\n{title}")
    for fr in frames:
        if test(fr):
            print(f"  {fr['time']}  {fr['location']:<15} {fr['description']}")

d = lambda fr: fr["description"].lower()
show("Person at Main Gate", lambda fr: fr["location"] == "Main Gate" and ("person" in d(fr) or "man" in d(fr)))
show("Truck / F150", lambda fr: "f150" in d(fr) or "truck" in d(fr))
show("Van, car, sedan", lambda fr: any(w in d(fr) for w in ["van", "sedan", "car"]))
show("Gate open", lambda fr: "open" in d(fr))