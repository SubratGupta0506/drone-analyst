#!/usr/bin/env python3
"""
SemanticIndex: ChromaDB vector index for drone frames with sentence-transformers.
Supports optional daypart tagging ([night]/[day]) for improved night-time retrieval.
"""
import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from pathlib import Path
from typing import List, Dict, Optional

from models import Frame, DetectedObject
from alerts import is_night, CONFIG


class SemanticIndex:
    """Vector index for frame descriptions with optional daypart tagging."""

    def __init__(self, path: str, daypart_tag: bool = False):
        """
        Initialize ChromaDB persistent client and sentence-transformers model.

        Args:
            path: Directory path for ChromaDB persistence.
            daypart_tag: If True, prefix embedded text with [night] or [day].
        """
        self.path = path
        self.daypart_tag = daypart_tag

        # ChromaDB persistent client
        self.client = chromadb.PersistentClient(
            path=path,
            settings=Settings(anonymized_telemetry=False)
        )
        # Get or create collection with cosine distance
        self.collection = self.client.get_or_create_collection(
            name="frames",
            metadata={"hnsw:space": "cosine"}
        )
        # Sentence transformer model
        self.model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")

    def build_text(self, frame: Frame, objects: List[DetectedObject]) -> str:
        """
        Construct text for embedding from frame and detected objects.

        Format:
        [night] Frame {frame_id} at {location}, {time}. {description}. Objects: {object_list}
        [day]   Frame {frame_id} at {location}, {time}. {description}. Objects: {object_list}

        Object format: "color make type (activity)" or "type (activity)" if no color/make.
        """
        parts = []

        # Daypart tag if enabled
        if self.daypart_tag:
            night = is_night(frame.time, CONFIG["night_start"], CONFIG["night_end"])
            parts.append("[night]" if night else "[day]")

        # Base frame info
        parts.append(f"Frame {frame.frame_id} at {frame.location}, {frame.time}.")
        parts.append(frame.description)

        # Objects
        if objects:
            obj_strs = []
            for obj in objects:
                obj_parts = []
                if obj.color:
                    obj_parts.append(obj.color)
                if obj.make:
                    obj_parts.append(obj.make)
                else:
                    obj_parts.append(obj.type)
                obj_str = " ".join(obj_parts)
                if obj.activity:
                    obj_str += f" ({obj.activity})"
                obj_strs.append(obj_str)
            parts.append(f"Objects: {', '.join(obj_strs)}")

        return " ".join(parts)

    def add_frame(self, frame: Frame, objects: List[DetectedObject]) -> None:
        """
        Upsert frame embedding into ChromaDB.

        Uses frame_id as the document ID for idempotent re-runs.
        """
        text = self.build_text(frame, objects)
        embedding = self.model.encode(text).tolist()

        self.collection.upsert(
            ids=[str(frame.frame_id)],
            documents=[text],
            embeddings=[embedding],
            metadatas=[{
                "location": frame.location,
                "time": frame.time,
                "minutes": frame.minutes
            }]
        )

    def count(self) -> int:
        """Return number of frames in the index."""
        return self.collection.count()

    def semantic_search(self, query: str, k: int = 5) -> List[Dict]:
        """
        Semantic search for similar frames.

        Returns list of dicts with: id, document, distance, metadata.
        """
        if not query.strip():
            return []

        query_embedding = self.model.encode(query).tolist()
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=k,
            include=["documents", "distances", "metadatas"]
        )

        if not results["ids"] or not results["ids"][0]:
            return []

        out = []
        for i, doc_id in enumerate(results["ids"][0]):
            out.append({
                "id": doc_id,
                "document": results["documents"][0][i],
                "distance": results["distances"][0][i],
                "metadata": results["metadatas"][0][i]
            })
        return out


# ------------------------------------------------------------------ Demo / Verification
if __name__ == "__main__":
    from pipeline import load_frames, extract_objects

    base = Path(__file__).resolve().parent.parent
    data_path = base / "data" / "sample_data.json"

    frames = load_frames(str(data_path))
    print(f"Loaded {len(frames)} frames from sample_data.json\n")

    # Create two indexes: plain and tagged
    plain_idx = SemanticIndex("data/chroma_plain", daypart_tag=False)
    tagged_idx = SemanticIndex("data/chroma_tagged", daypart_tag=True)

    # Populate both
    for fr in frames:
        objs = extract_objects(fr.description)
        plain_idx.add_frame(fr, objs)
        tagged_idx.add_frame(fr, objs)

    # --- Count verification ---
    plain_count = plain_idx.count()
    tagged_count = tagged_idx.count()
    print(f"=== Count Verification ===")
    print(f"Plain index:  {plain_count} frames")
    print(f"Tagged index: {tagged_count} frames")
    print(f"Expected:     {len(frames)} frames")
    print(f"PASS" if plain_count == tagged_count == len(frames) else "FAIL")
    print()

    # --- Re-run idempotency check ---
    print("=== Re-run Idempotency ===")
    for fr in frames:
        objs = extract_objects(fr.description)
        plain_idx.add_frame(fr, objs)
        tagged_idx.add_frame(fr, objs)
    plain_count2 = plain_idx.count()
    tagged_count2 = tagged_idx.count()
    print(f"After re-add: Plain={plain_count2}, Tagged={tagged_count2}")
    print(f"PASS" if plain_count2 == plain_count and tagged_count2 == tagged_count else "FAIL")
    print()

    # --- Side-by-side queries ---
    queries = [
        "suspicious activity at night",
        "person at main gate",
        "truck at garage"
    ]

    for query in queries:
        print(f"=== Query: '{query}' ===")
        plain_results = plain_idx.semantic_search(query, k=3)
        tagged_results = tagged_idx.semantic_search(query, k=3)

        print(f"{'Rank':<5} {'Idx':<6} {'Dist':<8} {'Time':<6} {'Location':<15} Document")
        print("-" * 100)

        for rank, (p, t) in enumerate(zip(plain_results, tagged_results), 1):
            if p:
                doc_preview = p["document"][:80]
                print(f"{rank:<5} {'plain':<6} {p['distance']:.4f}   {p['metadata']['time']:<6} {p['metadata']['location']:<15} {doc_preview}")
            if t:
                doc_preview = t["document"][:80]
                print(f"{rank:<5} {'tagged':<6} {t['distance']:.4f}   {t['metadata']['time']:<6} {t['metadata']['location']:<15} {doc_preview}")
        print()

    # --- PASS/FAIL Checks ---
    print("=== PASS/FAIL Checks ===")

    # Check 1: Both indexes have 50 frames
    check1 = plain_idx.count() == 50 and tagged_idx.count() == 50
    print(f"1. Both indexes have 50 frames: {'PASS' if check1 else 'FAIL'}")

    # Check 2: Re-run produces same counts (already verified above)
    check2 = plain_count2 == plain_count and tagged_count2 == tagged_count
    print(f"2. Re-run idempotent (same counts): {'PASS' if check2 else 'FAIL'}")

    # Check 3: "suspicious activity at night" on tagged - at least 1 top-3 is nighttime (21:00-05:00)
    night_results = tagged_idx.semantic_search("suspicious activity at night", k=3)
    has_night = any(
        is_night(r["metadata"]["time"], CONFIG["night_start"], CONFIG["night_end"])
        for r in night_results
    )
    check3 = has_night
    print(f"3. Tagged night query returns night frame in top-3: {'PASS' if check3 else 'FAIL'}")

    # Check 4: "truck at garage" on both - at least 1 top-3 is at Garage
    plain_truck = plain_idx.semantic_search("truck at garage", k=3)
    tagged_truck = tagged_idx.semantic_search("truck at garage", k=3)
    plain_has_garage = any(r["metadata"]["location"].lower() == "garage" for r in plain_truck)
    tagged_has_garage = any(r["metadata"]["location"].lower() == "garage" for r in tagged_truck)
    check4 = plain_has_garage and tagged_has_garage
    print(f"4. 'truck at garage' returns Garage frame in top-3 (both): {'PASS' if check4 else 'FAIL'}")

    # Check 5: Empty query returns empty list
    empty_plain = plain_idx.semantic_search("", k=3)
    empty_tagged = tagged_idx.semantic_search("", k=3)
    check5 = len(empty_plain) == 0 and len(empty_tagged) == 0
    print(f"5. Empty query returns empty list: {'PASS' if check5 else 'FAIL'}")

    print()
    all_pass = all([check1, check2, check3, check4, check5])
    print(f"OVERALL: {'ALL PASS' if all_pass else 'SOME FAIL'}")

    plain_idx.client.close()
    tagged_idx.client.close()