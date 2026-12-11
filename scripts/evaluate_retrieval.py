"""M6 evidence: measure retrieval on a labelled query set, not on vibes.

Reports hit@k and MRR for k = 3/5/10, for two embedding models, with and without
the supplementary corpus. The negative-control query must stay far from the corpus.
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ingest.embed import Embedder

OUT = ROOT / "artifacts" / "retrieval_eval.md"
QUERIES = ROOT / "evaluation" / "queries.json"
MODELS = ["BAAI/bge-small-en-v1.5", "sentence-transformers/all-MiniLM-L6-v2"]


def resolve(rows: list[dict], specs: list[dict]) -> set[str]:
    """A gold spec matches only inside the intended file, so a stray mention elsewhere doesn't count."""
    ids = set()
    for spec in specs:
        for row in rows:
            if row["metadata"]["source_path"] == spec["path"] and spec["contains"].lower() in row["document"].lower():
                ids.add(row["id"])
    assert ids, f"gold spec matched nothing: {spec}"
    return ids


def main() -> None:
    rows = [json.loads(line) for line in (ROOT / "data" / "chunks.jsonl").read_text().splitlines()]
    queries = json.loads(QUERIES.read_text())
    positive = [q for q in queries if q["gold"]]

    for query in positive:
        query["gold_ids"] = resolve(rows, query["gold"])

    lines = ["# Retrieval evaluation", "", f"{len(positive)} labelled queries plus 1 negative control.", ""]
    summary = {}

    for model_name in MODELS:
        embedder = Embedder(model_name)
        if model_name != MODELS[0]:
            embedder.model.max_seq_length = 512
        docs = np.array(embedder.encode_documents([row["document"] for row in rows]), dtype="float32")
        query_vectors = np.array(
            [embedder.encode_query(q["question"]) for q in positive], dtype="float32"
        )
        scores = query_vectors @ docs.T  # normalized: cosine

        for scope in ("all", "primary-only"):
            allowed = (
                np.ones(len(rows), dtype=bool)
                if scope == "all"
                else np.array([row["metadata"]["source"] == "primary" for row in rows])
            )
            scoped = np.where(allowed, scores, -np.inf)
            order = np.argsort(-scoped, axis=1)
            if scope == "all":
                order_all = order

            for k in (3, 5, 10):
                hits = 0
                reciprocal = []
                for index, query in enumerate(positive):
                    ranked = [rows[i]["id"] for i in order[index, :k]]
                    if query["gold_ids"] & set(ranked):
                        hits += 1
                    rank = next(
                        (position for position, chunk_id in enumerate([rows[i]["id"] for i in order[index]], 1)
                         if chunk_id in query["gold_ids"]),
                        None,
                    )
                    reciprocal.append(1 / rank if rank else 0)
                key = f"{model_name.split('/')[-1]} | {scope} | k={k}"
                summary[key] = (hits / len(positive), float(np.mean(reciprocal)))

        # Negative control: nearest distance for an unrelated question.
        negative = next(q for q in queries if not q["gold"])
        negative_scores = docs @ np.array(embedder.encode_query(negative["question"]), dtype="float32")
        summary[f"{model_name.split('/')[-1]} | negative | top cosine"] = (float(negative_scores.max()), 0.0)

        lines += [f"## {model_name}", "", "| Scope | k | hit rate | MRR |", "| --- | ---: | ---: | ---: |"]
        for k in (3, 5, 10):
            for scope in ("all", "primary-only"):
                hit, mrr = summary[f"{model_name.split('/')[-1]} | {scope} | k={k}"]
                lines.append(f"| {scope} | {k} | {hit:.2f} | {mrr:.2f} |")
        lines += ["", f"Negative control top cosine: {negative_scores.max():.3f} (lower is better)", ""]

        # Per-query rank for the best configuration, so failures are visible.
        if model_name == MODELS[0]:
            lines += ["### Per-query first gold rank (bge, all sources)", "", "| Query | rank |", "| --- | ---: |"]
            for index, query in enumerate(positive):
                ranked = [rows[i]["id"] for i in order_all[index]]
                rank = next((p for p, cid in enumerate(ranked, 1) if cid in query["gold_ids"]), None)
                lines.append(f"| {query['id']} | {rank if rank else 'not in index'} |")
            lines.append("")

    OUT.write_text("\n".join(lines))
    for key, (hit, mrr) in summary.items():
        print(f"{key:48} {hit:.2f} {mrr:.2f}")
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
