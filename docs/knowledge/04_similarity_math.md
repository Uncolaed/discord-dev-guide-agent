# Similarity mathematics

**Purpose:** Dot product, cosine, distances, retrieval ranking, and score interpretation.  
**Relevant concepts:** similarity mathematics.  
**Read when:** working on M5–M6; use only the relevant section.  
**Related milestones:** M5–M6.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 10. Stage 5 — similarity mathematics and retrieval

**Learning status:** concepts covered; retrieval evaluation has not yet been run. The metrics and thresholds below are candidates, not final configuration.

### Mathematical foundations

For same-dimensional, nonzero vectors \(A,B\in\mathbb R^d\):

\[
A\cdot B=\sum_{i=1}^{d}A_iB_i=\lVert A\rVert_2\lVert B\rVert_2\cos\theta,
\qquad
\cos\theta=\frac{A\cdot B}{\lVert A\rVert_2\lVert B\rVert_2}.
\]

Cosine similarity is undefined if either norm is zero. It is a geometric similarity score, **not** a calibrated probability that the answer is correct. Euclidean (L2) and Manhattan (L1) distances are

\[
\lVert A-B\rVert_2=\sqrt{\sum_i(A_i-B_i)^2},
\qquad
\lVert A-B\rVert_1=\sum_i|A_i-B_i|.
\]

For nonzero \(v\), unit normalization is \(\hat v=v/\lVert v\rVert_2\). If **both** query and document vectors are unit-normalized, their dot product equals cosine similarity, and

\[
\lVert\hat A-\hat B\rVert_2^2=2-2\cos\theta.
\]

Therefore maximizing dot product/cosine or minimizing Euclidean distance yields the same ranking over the same normalized candidates, apart from floating-point effects and tie handling. This equivalence does **not** generally hold for unnormalized dot product or L1 distance. Similarity scores rank high to low; distance scores rank low to high.

**Worked example (illustrative):** Let \(A=(3,4)\), \(B=(4,3)\). Their dot product is \(24\); each norm is \(5\); cosine similarity is \(24/25=0.96\). Raw L2 distance is \(\sqrt{(3-4)^2+(4-3)^2}=\sqrt2\), and L1 distance is \(2\). The unit vectors are \((0.6,0.8)\) and \((0.8,0.6)\); their squared L2 distance is \(0.08=2-2(0.96)\). This checks the ranking identity without claiming a 0.96 probability of relevance.

Comparing one query with \(N\) stored \(d\)-dimensional vectors exhaustively costs \(O(Nd)\) arithmetic operations. Approximate nearest-neighbor indexing may reduce query work, with accuracy, build-time, and memory trade-offs to study in Stage 6. For *independently sampled isotropic unit vectors*, cosine similarity has mean 0 and variance \(1/d\). This is a theoretical reference distribution; real learned embeddings and document corpora need not follow it, so it supplies no ready-made relevance threshold.

### Retrieval pipeline

1. Receive the user query. **Done when** the input and intended corpus are known.
2. Generate a query embedding using the compatible model version, preprocessing, and query format. **Done when** it has the expected dimension and valid finite values.
3. Compare it with indexed document embeddings using the chosen metric. **Done when** scores are associated with chunk IDs.
4. Rank candidates in the correct direction for that metric. **Done when** ordering is deterministic for ties or tie behavior is documented.
5. Select Top-K candidates. **Done when** candidate count respects the configured K and available corpus.
6. Apply a relevance threshold or another evidence filter if evaluation supports it. **Done when** weak matches can be rejected without hiding known relevant passages at an unacceptable rate.
7. Return original chunk text, source metadata, metric name, score, and ordering to the agent. **Done when** each passage is traceable to a source and the agent can recognize insufficient evidence.

### Proposed engineering approach

- Start with cosine similarity, subject to the selected embedding model's recommended metric. Normalized dot product is a mathematically equivalent candidate when both sides are normalized.
- Compare Top-K values **3, 5, and 10** on representative questions. Measure relevant retrieval, missing evidence, and extra irrelevant context; select K from results.
- Calibrate any threshold from actual retrieval results, including answerable and unanswerable questions. A high nearest-neighbor score alone cannot establish that the retrieved document answers the question.
- Preserve metric name, score direction, individual scores, source paths, and selected K in traces. Do not label similarity as a confidence probability.
- Check whether the quiz's “Invalid Shard” question is answerable inside the assigned Activities/Tutorials corpus. The earlier discussion described a Gateway Close Event example; confirm whether these refer to the same sample question before treating either wording as exact.

### Embedding compatibility and failure cases

Query and document embeddings must inhabit a compatible vector space. Equal dimension is necessary for a dot product but does not establish semantic compatibility. Changing the model or materially changing its embedding pipeline normally calls for regenerating document vectors and rebuilding the index. A model's input token capacity and its output vector dimension are independent properties.

| Failure | Check or response |
| --- | --- |
| Large vector magnitudes dominate raw dot-product ranking | Normalize if appropriate for the model, or use the recommended metric. |
| Zero, nonfinite, or wrong-dimension vectors | Reject or handle before cosine/search; never silently score invalid vectors. |
| Top-K too large adds irrelevant context; too small omits support | Compare K = 3, 5, 10 against labeled questions. |
| Threshold too strict rejects useful evidence | Measure false rejections on answerable queries before setting it. |
| Nearest available chunk does not answer the question | Inspect support and permit an insufficient-evidence answer. |
| Incompatible embedding models are mixed | Verify model/configuration identity as well as dimension; re-embed after changes. |
| Distance scores are treated as similarities | Record metric and score direction; check rankings against hand-calculated vectors. |

**Pending decisions:** final embedding model and normalization; similarity metric and vector database; Top-K and evidence filtering; exact versus approximate search. Resolve these with corpus-based retrieval evaluation, not intuition alone.
