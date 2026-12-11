# Testing and evaluation

**Purpose:** Ground truth, ranking and answer metrics, ablations, and execution traces.  
**Relevant concepts:** testing and evaluation.  
**Read when:** working on M6–M10; use only the relevant section.  
**Related milestones:** M6–M10.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 14. Stage 9 — testing and evaluation

**Learning status:** evaluation design covered; no project runs, ground-truth annotations, thresholds, or measured results exist yet. Successful code execution is a separate property from useful and correct AI output.

### Evaluation principles and ground truth

Evaluate document processing, embeddings, index behavior, tool routing, arguments, memory, time, and answer generation independently, then run complete user scenarios. Keep **index recall** (ANN versus exact neighbors), **retrieval relevance** (passages versus the question), **generation faithfulness** (claims supported by supplied evidence), **answer correctness** (claims factually true), and **tool-selection accuracy** separate. A high score on one does not prove another.

Build a small, manually verified evaluation dataset from the **permitted** official documentation and the actual quiz once available. Every record should have a stable test ID, question, expected tool set, argument requirements, relevant document/chunk IDs, verified reference answer or expected abstention, required prior conversation turns/thread setup, corpus answerability, and graded relevance labels where useful. Record the documentation revision and annotation rationale so a changed corpus can be rechecked. If the corpus contains no support for a question, label it unanswerable rather than assign a fabricated relevant chunk.

### Mathematical foundations

For a defined binary decision with true positives \(TP\), false positives \(FP\), and false negatives \(FN\):

\[
\mathrm{Precision}=\frac{TP}{TP+FP},\quad
\mathrm{Recall}=\frac{TP}{TP+FN},\quad
F_1=\frac{2PR}{P+R}.
\]

Here \(P\) and \(R\) are precision and recall. State a convention for zero denominators (or report the metric as undefined) before computing aggregates. For a query with a fully annotated set of relevant corpus items:

\[
P@K=\frac{\#\text{ relevant items in first }K}{K},\qquad
R@K=\frac{\#\text{ relevant items in first }K}{\#\text{ relevant items in corpus}}.
\]

Use a consistent **document or chunk** relevance unit, a fixed K, and an explicit policy if fewer than K results are returned. Recall@K is undefined without a known relevant-item denominator; it is different from Stage 6's ANN index Recall@K, whose reference set is exact nearest neighbors.

Reciprocal rank is \(1/r\) for the first relevant item at rank \(r\), or 0 if absent. Mean reciprocal rank is the arithmetic mean of those per-query values. With relevance grade \(g_i\) at one-indexed rank \(i\),

\[
\mathrm{DCG}@K=\sum_{i=1}^{K}\frac{2^{g_i}-1}{\log_2(i+1)},\qquad
\mathrm{NDCG}@K=\frac{\mathrm{DCG}@K}{\mathrm{IDCG}@K}
\]

when ideal DCG is positive. Define a convention for an unanswerable query with \(\mathrm{IDCG}=0\). **Claim-based faithfulness** is supported factual claims divided by all factual claims in an answer; annotate claim boundaries and mark claim-free answers separately. **Exact tool-set accuracy** is the number of questions whose called-tool-name set equals the expected set divided by the number of evaluated questions. This set metric ignores argument correctness and call order, so assess both separately.

**Worked example (illustrative):** A query has 3 annotated relevant chunks. Two appear in the first five retrieved results, with the first at rank 2. Then \(P@5=2/5=0.4\), \(R@5=2/3\), and reciprocal rank \(=1/2=0.5\). These are invented numbers for teaching, not lab measurements.

### Component and scenario checks

| Component | Evidence to inspect |
| --- | --- |
| MDX processing | Source-versus-cleaned samples preserve headings, fenced code, warnings, and important component text. |
| Embeddings and retrieval | Relevant passages appear for paraphrases and exact terms; compare candidate models and chunkers on the same labeled questions. |
| Vector database | Confirm metric, ranking direction, dimensions, persistence, and relevant results; measure ANN index recall separately if needed. |
| Tool selection and arguments | Compare expected/actual tool-name sets; inspect search query focus and IANA timezone choice. |
| Memory | Resolve references in the same thread; isolate distinct threads; clarify when antecedent is absent. |
| Generation | Check source support, factual correctness, relevance, and appropriate insufficient-evidence responses. |
| Performance | Record latency, model/token usage when available, tool-call count, and limit/error outcomes. |

**Scenario inventory (verify exact quiz wording):** Discord Activities CSP/external API access; Gateway “Invalid Shard” and whether the allowed corpus covers it; current date; Linked Roles tutorial; multi-turn Linked Roles `.env` request with today's date; greeting without tools; invalid timezone; unanswerable question; separate conversation thread; empty search result; and tool exception. For the `.env` case, verify variable names against source passages and use placeholders. The scope check comes before treating Gateway or Linked Roles as answerable.

### Ablations and execution traces

Compare fixed versus structure-aware chunking; candidate text embedding models where practical; Top-K values 3, 5, and 10; memory enabled versus disabled on follow-ups; and RAG enabled versus disabled on source-dependent questions. Change one component at a time, hold the question set and other settings steady, and record actual results, costs, and limitations. Do not fill benchmark tables with estimates or invented success rates.

Store each run as a structured JSON or JSONL trace with test ID, question, thread ID, tool names and validated arguments, retrieved chunk IDs/text/source metadata/metric/scores, actual tool outputs, final answer, latency, errors/limits, and evaluation outcomes. Redact credentials and other sensitive values. The trace need not contain private model reasoning. Keep corpus revision, model/configuration, and experiment variant alongside results so runs are comparable.

### Proposed test tooling and acceptance

Use `pytest` for deterministic metric, parsing, time, graph-routing, and database checks; implement the basic retrieval metrics in Python. Manually verify reference answers against the official permitted docs. [pytest documentation](https://docs.pytest.org/en/stable/). [Ragas](https://docs.ragas.io/en/stable/), [DeepEval](https://github.com/confident-ai/deepeval), and [LangSmith](https://docs.langchain.com/langsmith/observability) are optional aids for evaluation or traces, not chosen dependencies. Treat LLM-as-a-judge scores as estimates that can disagree with checked evidence.

**Acceptance checks for the eventual build:** every confirmed assignment question has an actual execution trace with inspectable retrieved evidence; tool choice and arguments are checked; multi-turn references and timezone behavior work; unsupported answers are identified; retrieval failures can be distinguished from generation failures; and the eventual README reports measured results and known limitations. Set numerical pass thresholds only after the dataset and grading rubric are fixed.

**Pending decisions:** final evaluation questions and relevance annotations, retrieval/generation configuration, optional evaluation framework, performance targets, acceptance thresholds, and actual corpus coverage.
