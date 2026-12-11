"""Text embeddings for the docs corpus (M4).

Documents are embedded as-is. Queries get the retrieval instruction BGE was
trained with; BGE is asymmetric — embedding a query like a document measurably
loses retrieval quality.

Embeddings are L2-normalized, so cosine distance and inner product rank
identically, and Chroma's cosine space returns the value we expect.
"""

from __future__ import annotations

from dataclasses import dataclass

MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
EXPECTED_DIM = 384


@dataclass
class Embedder:
    model_name: str = MODEL_NAME
    device: str | None = None

    def __post_init__(self) -> None:
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(self.model_name, device=self.device)
        getter = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dimension = getter()
        self.max_seq = self.model.max_seq_length

    def encode_documents(self, texts: list[str], batch_size: int = 64) -> list[list[float]]:
        vectors = self.model.encode(
            texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False
        )
        return vectors.tolist()

    def encode_query(self, query: str) -> list[float]:
        return self.model.encode(
            [f"{QUERY_INSTRUCTION}{query}"], normalize_embeddings=True, show_progress_bar=False
        )[0].tolist()

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(text, truncation=False)["input_ids"])
