"""Tests for semantic indexing: SemanticIndex class with ChromaDB."""
import os
import tempfile
import pytest

from models import Frame
from semantic_index import SemanticIndex


@pytest.mark.slow
def test_t11_semantic_search_person():
    """T11: search by meaning finds frames about suspicious person activity"""
    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        # Add frames with person-related content
        frames = [
            Frame(
                frame_id=1,
                time="00:01",
                minutes=1,
                location="Main Gate",
                altitude_m=31,
                x=5.73,
                y=47.98,
                description="A person is standing near the closed Main Gate under the floodlight."
            ),
            Frame(
                frame_id=2,
                time="10:00",
                minutes=600,
                location="Garage",
                altitude_m=21.6,
                x=80.76,
                y=33.58,
                description="A Blue Ford F150 pickup truck is parked in front of the Garage bay door."
            ),
            Frame(
                frame_id=3,
                time="22:00",
                minutes=1320,
                location="Back Perimeter",
                altitude_m=15.7,
                x=47.47,
                y=95.05,
                description="Security floodlights illuminate an undisturbed section with a person watching."
            ),
        ]

        for frame in frames:
            frame_objs = [obj for obj in [] if False]  # No objects for simplicity
            idx.add_frame(frame, frame_objs)

        # Search for person
        results = idx.semantic_search("person loitering", top_k=5)

        assert len(results) > 0, "Should find at least one result for 'person loitering'"

        # Results should have expected structure
        for r in results:
            assert "id" in r
            assert "document" in r
            assert "distance" in r
            assert "metadata" in r

        idx.client.close()


@pytest.mark.slow
def test_t13_empty_index_search():
    """T13: searching empty semantic index returns empty list, no crash"""
    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        # Search without adding anything
        results = idx.semantic_search("anything", k=5)

        assert results == [], f"Expected empty list for empty index, got {results}"

        idx.client.close()


@pytest.mark.slow
def test_t14_semantic_duplicates_handled():
    """T14: semantic index handles duplicate content gracefully"""
    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        # Same content added twice
        frame1 = Frame(
            frame_id=1,
            time="10:00",
            minutes=600,
            location="A",
            altitude_m=10,
            x=1.0,
            y=1.0,
            description="Person at A"
        )

        # Add same frame twice - should be idempotent
        idx.add_frame(frame1, [])
        idx.add_frame(frame1, [])

        # Should still have count of 1 (upsert behavior)
        assert idx.count() == 1, f"Expected 1 frame (duplicate should be upserted), got {idx.count()}"

        idx.client.close()


@pytest.mark.slow
def test_t19_semantic_performance():
    """T19: semantic indexing scales - 100 frames, query in < 2s"""
    import time

    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        # Add 100 frames
        start_time = time.time()
        for i in range(100):
            frame = Frame(
                frame_id=i,
                time=f"{i % 24:02d}:00",
                minutes=i * 60,
                location=f"Location{i % 10}",
                altitude_m=10.0 + i,
                x=float(i),
                y=float(i + 1),
                description=f"A person at location {i % 10} during night hours."
            )
            idx.add_frame(frame, [])

        add_time = time.time() - start_time

        # Query
        query_start = time.time()
        results = idx.semantic_search("person during night", k=10)
        query_time = time.time() - query_start

        assert idx.count() == 100, f"Expected 100 frames, got {idx.count()}"

        idx.client.close()

        # Performance check
        assert add_time < 30.0, f"Semantic add time {add_time:.2f}s exceeds 30s threshold"
        assert query_time < 2.0, f"Semantic query time {query_time:.2f}s exceeds 2s threshold"


def test_semantic_model_loading():
    """Test that the sentence transformer model loads correctly"""
    from sentence_transformers import SentenceTransformer

    # This test is not slow because model should be cached after first load
    model = SentenceTransformer("all-MiniLM-L6-v2")
    assert model is not None

    # Test encoding works
    embeddings = model.encode(["test sentence", "another sentence"])
    import numpy as np
    assert embeddings.shape == (2, 384), f"Expected shape (2, 384), got {embeddings.shape}"


def test_semantic_index_clear_and_rebuild():
    """Semantic index can be cleared and rebuilt"""
    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        # Add some frames
        frame1 = Frame(
            frame_id=1,
            time="10:00",
            minutes=600,
            location="A",
            altitude_m=10,
            x=1.0,
            y=1.0,
            description="Person at A"
        )
        idx.add_frame(frame1, [])

        # Clear collection
        idx.client.delete_collection("frames")
        idx.collection = idx.client.create_collection(
            name="frames",
            metadata={"hnsw:space": "cosine"}
        )

        # Rebuild
        idx.add_frame(frame1, [])

        results = idx.semantic_search("person", k=5)
        assert len(results) >= 1, "Should find results after rebuild"

        idx.client.close()


@pytest.mark.slow
def test_semantic_search_with_objects():
    """Semantic search works with detected objects included"""
    from models import DetectedObject

    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        frame = Frame(
            frame_id=1,
            time="10:00",
            minutes=600,
            location="Garage",
            altitude_m=21.6,
            x=80.76,
            y=33.58,
            description="A Blue Ford F150 pickup truck is parked in front of the Garage bay door."
        )
        objects = [DetectedObject(type="truck", color="Blue", make="Ford F150", activity="parked")]

        idx.add_frame(frame, objects)

        results = idx.semantic_search("blue truck", k=5)
        assert len(results) >= 1, "Should find truck result"

        idx.client.close()


@pytest.mark.slow
def test_semantic_empty_query():
    """Empty or whitespace query returns empty results"""
    with tempfile.TemporaryDirectory() as tmpdir:
        idx = SemanticIndex(tmpdir)

        results = idx.semantic_search("", k=5)
        assert results == [], "Empty query should return empty list"

        results = idx.semantic_search("   ", k=5)
        assert results == [], "Whitespace query should return empty list"

        idx.client.close()