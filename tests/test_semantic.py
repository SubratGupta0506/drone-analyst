"""Tests for semantic indexing: SemanticIndex class with ChromaDB. All slow (embedding model)."""
import gc
import time
from pathlib import Path

import pytest

from alerts import CONFIG, is_night
from models import DetectedObject, Frame
from pipeline import extract_objects, load_frames
from semantic_index import SemanticIndex

pytestmark = pytest.mark.slow

DATA = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"


def make_frame(fid, t, loc, desc):
    h, m = map(int, t.split(":"))
    return Frame(frame_id=fid, time=t, minutes=h * 60 + m, location=loc,
                 altitude_m=20.0, x=1.0, y=1.0, description=desc)


@pytest.fixture(scope="module")
def sample_index(tmp_path_factory):
    """Index of the real sample day, built once for this module."""
    path = tmp_path_factory.mktemp("chroma_sample")
    idx = SemanticIndex(str(path), daypart_tag=True)
    frames = load_frames(str(DATA))
    for fr in frames:
        idx.add_frame(fr, extract_objects(fr.description))
    idx.n_frames = len(frames)
    yield idx
    del idx
    gc.collect()


@pytest.fixture
def new_index(tmp_path):
    """Factory for fresh, empty indexes in pytest's tmp_path."""
    made = []

    def _make():
        idx = SemanticIndex(str(tmp_path / f"chroma_{len(made)}"))
        made.append(idx)
        return idx

    yield _make
    made.clear()
    gc.collect()


def test_t11_suspicious_person_surfaces_the_gate_loitering_event(sample_index):
    """T11: 'suspicious person' ranks a night frame first and puts 2+ Main Gate loitering frames in the top 5"""
    results = sample_index.semantic_search("suspicious person", k=5)
    top = [(r["metadata"]["time"], r["metadata"]["location"]) for r in results]
    print("\nT11 top 5:", top)
    loiter = {("00:01", "Main Gate"), ("00:06", "Main Gate"), ("00:11", "Main Gate")}
    assert len(loiter & set(top)) >= 2
    assert is_night(top[0][0], CONFIG["night_start"], CONFIG["night_end"])


def test_sample_index_has_every_frame(sample_index):
    """The sample index holds one entry per valid frame"""
    assert sample_index.count() == sample_index.n_frames


def test_indexing_same_frames_twice_keeps_count(sample_index):
    """Indexing the same frames again leaves count() unchanged"""
    before = sample_index.count()
    for fr in load_frames(str(DATA)):
        sample_index.add_frame(fr, extract_objects(fr.description))
    assert sample_index.count() == before


def test_t13_empty_index_returns_empty_list(new_index):
    """T13: searching an empty index returns [] without a crash"""
    idx = new_index()
    assert idx.count() == 0
    assert idx.semantic_search("anything", k=5) == []


def test_empty_and_blank_query_return_empty_list(new_index):
    """Empty or whitespace queries return []"""
    idx = new_index()
    idx.add_frame(make_frame(1, "10:00", "Garage", "A truck is parked."), [])
    assert idx.semantic_search("", k=5) == []
    assert idx.semantic_search("   ", k=5) == []


def test_t14_frame_added_at_runtime_is_searchable(new_index):
    """T14: a frame added at runtime is found by the next semantic query"""
    idx = new_index()
    idx.add_frame(make_frame(1, "10:00", "Garage", "A Blue Ford F150 is parked."),
                  [DetectedObject(type="truck", color="Blue", make="Ford F150")])
    idx.add_frame(make_frame(2, "03:10", "Back Perimeter", "A red motorcycle idles near the fence."), [])
    results = idx.semantic_search("motorcycle", k=1)
    assert results[0]["metadata"]["time"] == "03:10"


def test_t19_semantic_500_frames_under_60_seconds(new_index):
    """T19: indexing 500 synthetic frames and running one query takes under 60 s"""
    idx = new_index()
    descs = [
        "A person is standing near the Main Gate.",
        "A Blue Ford F150 pickup truck is parked at the Garage.",
        "The yard is quiet and empty.",
        "A white van is parked in the Parking Area.",
    ]
    start = time.perf_counter()
    for i in range(500):
        minutes = i * 1440 // 500
        idx.add_frame(make_frame(i + 1, f"{minutes // 60:02d}:{minutes % 60:02d}",
                                 "Main Gate", descs[i % 4]), [])
    index_s = time.perf_counter() - start

    q = time.perf_counter()
    results = idx.semantic_search("person at the gate", k=5)
    query_ms = (time.perf_counter() - q) * 1000

    print(f"\nT19B frames=500 index_s={index_s:.2f} query_ms={query_ms:.1f}")
    assert idx.count() == 500
    assert len(results) == 5
    assert index_s < 60