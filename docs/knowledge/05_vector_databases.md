# Vector databases

**Purpose:** Exact search, HNSW, IVF, PQ, Chroma proposal, and index recall.  
**Relevant concepts:** vector databases.  
**Read when:** working on M5–M6; use only the relevant section.  
**Related milestones:** M5–M6.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 11. Stage 6 — vector databases and indexing

**Learning status:** indexing methods covered; the actual corpus has not been indexed or benchmarked. ChromaDB is the proposed starting database, subject to the quiz and implementation evaluation.

### Scientific foundations

A vector database stores embeddings with unique IDs, original chunk text, and source metadata, then searches for nearby vectors under a configured metric. **Exact KNN** scores every stored vector and returns the true nearest neighbors under that metric. **Approximate nearest-neighbor (ANN)** indexes reduce the candidate set or use approximate representations; they can miss an exact nearest neighbor. Index recall measures that search approximation, while semantic relevance asks whether retrieved passages address the question, and answer correctness asks whether the agent's claims are true. These are separate evaluations.

| Index | Search idea | Key trade-off |
| --- | --- | --- |
| Flat | Score all vectors exhaustively | Exact result; work grows with corpus size. |
| HNSW | Navigate a hierarchy of proximity graphs | Fast approximate search; graph memory and parameter tuning. |
| IVF | Assign vectors to coarse clusters, then probe selected lists | Fewer comparisons; can miss neighbors in unprobed lists. |
| PQ | Encode subvectors using learned codebooks | Lower vector storage; compression changes distances. |

HNSW can be described as a graph \(G=(V,E)\) with vector records as nodes and neighbor links as edges, organized across layers. Its main tuning concepts are neighbor count \(M\), build-time candidate breadth `ef_construction`, and query-time breadth `ef_search`. IVF commonly uses K-means for coarse partitions; `nlist` is the number of lists and `nprobe` the lists searched. PQ may be combined with IVF, but it is a distinct compression technique rather than another synonym for IVF. These are study alternatives, not algorithms to reimplement for this lab. [HNSW paper](https://arxiv.org/abs/1603.09320); [Faiss index guide](https://github.com/facebookresearch/faiss/wiki/Faiss-indexes).

### Mathematical foundations and worked example

For \(N\) indexed vectors of dimension \(d\), exact comparisons cost \(O(Nd)\) to compute scores. Fully sorting \(N\) scores costs \(O(N\log N)\); maintaining a size-\(K\) heap can select Top-K in \(O(N\log K)\) after scores are computed. Raw uncompressed vector storage is \(N\times d\times b\) bytes, where \(b\) is bytes per component; IDs, documents, metadata, and index structures add overhead.

For K-means clusters \(C_j\), the centroid and within-cluster objective are

\[
\mu_j=\frac{1}{|C_j|}\sum_{x_i\in C_j}x_i,
\qquad
J=\sum_j\sum_{x_i\in C_j}\lVert x_i-\mu_j\rVert_2^2.
\]

This form uses nonempty clusters. With roughly balanced IVF lists, an approximate candidate count is \((N/\texttt{nlist})\times\texttt{nprobe}\), plus the cost of finding lists. **Illustration:** 1,200 vectors divided into 12 balanced lists, probing 3 lists, gives about \(1{,}200/12\times3=300\) candidate vectors rather than 1,200. Real lists may be unequal and searching the candidate vectors still takes work.

For a fixed query and \(K\), index \(\mathrm{Recall@}K=|\mathrm{ExactTop}K\cap\mathrm{ANNTop}K|/K\). **Illustration:** if exact Top-4 IDs are `{a,b,c,d}` and ANN returns `{a,b,e,f}`, recall@4 is \(2/4=0.5\). This says nothing by itself about whether any passage answers the user's question.

### Proposed database and retrieval-tool design

- Start with **ChromaDB** as the local persistent database and one text collection for the permitted Discord documentation. Record unique chunk IDs, original text, source path, heading hierarchy, chunk index, and embedding-model/configuration identity. The current [Chroma collection configuration docs](https://docs.trychroma.com/docs/collections/configure) describe HNSW for single-node collections and configurable `l2`, `cosine`, and `ip` spaces; the installed library version and its supported creation API must be checked before coding.
- Start with cosine distance/similarity, subject to the selected embedding model's guidance. Configure the collection's metric explicitly at creation; verify returned score semantics against known vectors. Chroma's documented `cosine` result is a **distance** \(1-\text{cosine similarity}\), so a lower returned value ranks closer. Do not present that distance as a probability or silently treat it as a higher-is-better score. [Chroma metric documentation](https://docs.trychroma.com/docs/collections/configure).
- Keep multimodal embeddings in a separate, compatible collection unless evidence supports another architecture. A CLIP text/image space must not be mixed with unrelated text-model vectors merely because dimensions happen to match.
- Use the database's supported index rather than implementing HNSW, IVF, or PQ. If ANN recall is measured, compare against an exact flat-search reference on the **same** vectors and metric. Record library versions and index settings. [Faiss](https://github.com/facebookresearch/faiss) and [pgvector](https://github.com/pgvector/pgvector) are alternatives to discuss in the future README, not selected components.

`search_discord_docs(query)` should: (1) embed the query with the compatible model/configuration; (2) search the text collection; (3) retrieve configurable Top-K candidates; (4) apply only an evaluated evidence filter; (5) return original chunk text, IDs, metadata, metric name and distances/scores; (6) explicitly handle empty or insufficient evidence; and (7) record retrieved context in execution traces. Define whether the tool returns a distance, a converted similarity, or both, and preserve the metric's ranking direction.

### Failure cases and later acceptance checks

| Failure | Detection or response |
| --- | --- |
| Original text omitted | Read back an indexed record and verify the full chunk and source metadata. |
| Incompatible dimensions or embedding spaces | Validate configuration on write and query; rebuild after model changes. |
| Wrong metric or reversed rank order | Compare database results with hand-scored reference vectors. |
| Duplicate IDs or repeat indexing | Use a deterministic ID/update policy and compare counts across repeat ingests. |
| Stale index after source changes | Track source version/content hash and verify refresh behavior. |
| ANN settings miss exact neighbors | Measure Recall@K against exact results when approximation matters. |
| High index recall but irrelevant passages | Evaluate question-to-document relevance separately. |
| Infrastructure exceeds lab needs | Keep the initial design local and document why the chosen database suffices. |

**Proposed acceptance criteria:** persistence survives an application restart; stored records contain expected vectors, documents, and metadata; results include source and score/distance semantics; a reference-vector query verifies the configured metric; repeat indexing produces no uncontrolled duplicates; invalid vectors and empty results have explicit behavior; actual assignment questions are tested with retrieved context in traces; and the final README justifies Chroma against alternatives. The quiz may add or override requirements.

**Pending decisions:** final embedding model, chunk size/overlap, Chroma version and index configuration, Top-K and relevance filter, multimodal collection architecture, actual corpus size, and retrieval benchmarks.
