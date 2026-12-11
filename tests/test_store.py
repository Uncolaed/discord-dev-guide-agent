
import pytest

from ingest.store import DocsIndex


@pytest.fixture()
def rows():
    return [
        {"id": "a", "document": "The CSP header blocks external fetches.", "metadata": {"source_path": "p1", "source": "primary", "heading_path": ["A"], "n_tokens": 8}},
        {"id": "b", "document": "Linked roles require role connection metadata.", "metadata": {"source_path": "p2", "source": "primary", "heading_path": ["B", "C"], "n_tokens": 7}},
        {"id": "c", "document": "Invalid shard closes the gateway connection.", "metadata": {"source_path": "p3", "source": "supplementary", "heading_path": ["Gateway"], "n_tokens": 7}},
    ]


@pytest.fixture()
def vectors():
    return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def test_build_then_query_ranks_the_matching_vector_first(tmp_path, rows, vectors):
    index = DocsIndex(tmp_path)
    assert index.build(rows, vectors)["count"] == 3

    hits = index.search([1.0, 0.0, 0.0], k=3)
    assert hits[0].chunk_id == "a"
    assert hits[0].distance == pytest.approx(0.0, abs=1e-6)
    assert hits[-1].distance > 0.5


def test_metadata_survives_the_round_trip(tmp_path, rows, vectors):
    index = DocsIndex(tmp_path)
    index.build(rows, vectors)
    hit = index.search([0.0, 1.0, 0.0], k=1)[0]
    assert hit.metadata["source_path"] == "p2"
    assert hit.metadata["heading_path"] == "B > C"
    assert hit.text == "Linked roles require role connection metadata."


def test_index_survives_a_restart(tmp_path, rows, vectors):
    DocsIndex(tmp_path).build(rows, vectors)
    reopened = DocsIndex(tmp_path)
    assert reopened.count() == 3
    assert reopened.search([0.0, 0.0, 1.0], k=1)[0].chunk_id == "c"


def test_reingest_does_not_duplicate(tmp_path, rows, vectors):
    index = DocsIndex(tmp_path)
    index.build(rows, vectors)
    report = index.build(rows, vectors)
    assert report == {"upserted": 3, "deleted": 0, "count": 3}


def test_reingest_deletes_rows_whose_source_disappeared(tmp_path, rows, vectors):
    index = DocsIndex(tmp_path)
    index.build(rows, vectors)
    report = index.build(rows[:2], vectors[:2])
    assert report["deleted"] == 1
    assert index.count() == 2
    assert index.search([0.0, 0.0, 1.0], k=2)[0].chunk_id in {"a", "b"}


def test_where_filter_restricts_by_source(tmp_path, rows, vectors):
    index = DocsIndex(tmp_path)
    index.build(rows, vectors)
    hits = index.search([0.0, 0.0, 1.0], k=3, where={"source": "primary"})
    assert {hit.chunk_id for hit in hits} == {"a", "b"}
