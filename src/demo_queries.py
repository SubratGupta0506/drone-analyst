#!/usr/bin/env python3
"""
Demo queries for the Drone Security Analyst prototype.
Read-only queries against the SQLite database and ChromaDB index.
"""
from pathlib import Path

from database import FrameDB
from semantic_index import SemanticIndex


def main():
    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    chroma_path = base / "data" / "chroma"

    db = FrameDB(str(db_path))
    sem_idx = SemanticIndex(str(chroma_path), daypart_tag=True)

    # Query 1: by_object("truck")
    print("=== by_object('truck') ===")
    for row in db.by_object("truck"):
        print(f"  {row['time']}  {row['location']:<15} {row['description'][:50]}")
    print()

    # Query 2: by_time("00:00","01:00")
    print("=== by_time('00:00', '01:00') ===")
    for row in db.by_time("00:00", "01:00"):
        print(f"  {row['time']}  {row['location']:<15} {row['description'][:50]}")
    print()

    # Query 3: by_location("Garage")
    print("=== by_location('Garage') ===")
    for row in db.by_location("Garage"):
        print(f"  {row['time']}  {row['description'][:50]}")
    print()

    # Query 4: get_alerts("HIGH")
    print("=== get_alerts('HIGH') ===")
    for row in db.get_alerts("HIGH"):
        print(f"  {row['time']}  {row['rule']}  {row['message'][:60]}")
    print()

    # Query 5: semantic_search("suspicious activity at night")
    print("=== semantic_search('suspicious activity at night') ===")
    for r in sem_idx.semantic_search("suspicious activity at night", k=3):
        loc = r["metadata"]["location"]
        t = r["metadata"]["time"]
        doc = r["document"][:60]
        print(f"  {t}  {loc:<15} {doc}")
    print()

    # Query 6: semantic_search("vehicle at the garage")
    print("=== semantic_search('vehicle at the garage') ===")
    for r in sem_idx.semantic_search("vehicle at the garage", k=3):
        loc = r["metadata"]["location"]
        t = r["metadata"]["time"]
        doc = r["document"][:60]
        print(f"  {t}  {loc:<15} {doc}")

    db.close()
    sem_idx.client.close()


if __name__ == "__main__":
    main()