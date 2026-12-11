import math

import pytest

from ingest.embed import EXPECTED_DIM, QUERY_INSTRUCTION, Embedder


@pytest.fixture(scope="module")
def embedder():
    try:
        return Embedder()
    except Exception as error:  # noqa: BLE001 - model not cached and no network
        pytest.skip(f"embedding model unavailable: {error}")


def test_dimension_is_the_documented_one(embedder):
    assert embedder.dimension == EXPECTED_DIM


def test_document_vectors_are_normalized_and_finite(embedder):
    vectors = embedder.encode_documents(["hello world", "another passage"])
    assert len(vectors) == 2
    for vector in vectors:
        assert len(vector) == EXPECTED_DIM
        assert all(math.isfinite(value) for value in vector)
        assert abs(math.sqrt(sum(value * value for value in vector)) - 1.0) < 1e-5


def test_query_encoding_is_asymmetric(embedder):
    text = "How do I secure my credentials?"
    as_document = embedder.encode_documents([text])[0]
    as_query = embedder.encode_query(text)
    assert as_query != as_document
    assert embedder.encode_query(text) == embedder.encode_query(text)


def test_query_instruction_is_configured():
    assert QUERY_INSTRUCTION.endswith(": ")
