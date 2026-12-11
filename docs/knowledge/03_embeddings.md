# Embeddings

**Purpose:** Contextual token vectors, pooling, normalization, training intuition, and model candidates.  
**Relevant concepts:** embeddings.  
**Read when:** working on M4; use only the relevant section.  
**Related milestones:** M4.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 9. Stage 4 — embeddings

**Learning status:** material covered; understanding check pending. These foundations explain candidate approaches. They do not select a model or start implementation.

### Scientific foundations

An embedding is a learned mapping from an input into a real-valued vector space. A token ID is only a vocabulary identifier; its numerical value does not encode semantic distance. A typical transformer text-embedding pipeline is **tokenization → token-embedding lookup → contextual transformer layers → pooling → optional normalization**. The embedding lookup starts with a matrix of shape \(V_{\mathrm{vocab}}\times d\), where \(V_{\mathrm{vocab}}\) is vocabulary size and \(d\) is embedding dimension. Contextual layers use self-attention so a token's representation can change with surrounding tokens. Pooling turns the sequence of contextual token representations into a single text vector.

Contrastive training encourages related inputs to have nearby representations and unrelated inputs to be farther apart under a chosen similarity or distance measure. The triplet loss below illustrates this principle; it is not a claim that either candidate model uses that exact training objective. A larger vector dimension alone does not guarantee better retrieval: model training, domain fit, preprocessing, and the evaluation questions matter.

### Mathematical foundations

For \(v=(v_1,\ldots,v_d)\), the Euclidean magnitude and unit normalization are

\[
\lVert v\rVert_2=\sqrt{\sum_{i=1}^{d}v_i^2},\qquad
\hat v=\frac{v}{\lVert v\rVert_2}\quad\text{when }\lVert v\rVert_2>0.
\]

For token-state matrix \(X\), learned projection matrices create queries, keys, and values:

\[
Q=XW_Q,\qquad K=XW_K,\qquad V=XW_V,
\qquad
\operatorname{Attention}(Q,K,V)=\operatorname{softmax}\!\left(\frac{QK^T}{\sqrt{d_k}}\right)V.
\]

Here \(d_k\) is the key/query width. Softmax acts across the key positions for each query. For a score vector \(z\), \(\operatorname{softmax}(z)_i=e^{z_i}/\sum_j e^{z_j}\). In a real model, attention masks prevent padding tokens from contributing as content.

For contextual token vectors \(h_i\) and a set \(M\) of non-padding token positions, masked mean pooling is

\[
s=\frac{1}{|M|}\sum_{i\in M}h_i.
\]

An illustrative triplet objective is \(L=\max(0,d(a,p)-d(a,n)+m)\), where \(a\) is an anchor, \(p\) a related input, \(n\) an unrelated input, \(d\) a chosen distance, and \(m>0\) a margin. Training can update parameters by gradient descent: \(\theta_{\mathrm{new}}=\theta-\eta\nabla_{\theta}L\), with learning rate \(\eta>0\). This describes training science; the lab is proposed to use pretrained models.

**Worked examples (illustrative):** For \(v=(3,4)\), \(\lVert v\rVert_2=5\) and \(\hat v=(0.6,0.8)\). If an index contains 10,000 chunks, each stored as a 384-dimensional `float32` vector, raw vector bytes are \(10{,}000\times384\times4=15{,}360{,}000\) bytes (about 15.36 MB decimal). This excludes search-index structures, IDs, source text, metadata, and storage overhead. The count and dimension are hypothetical, not measured values for the lab or a selected model.

### Proposed engineering approach

- Use pretrained embedding models; custom training is not required by the current discussion.
- Evaluate `BAAI/bge-small-en-v1.5` and `all-MiniLM-L6-v2` for text retrieval on the same representative documentation questions. Treat both as candidates.
- Evaluate CLIP separately for the multimodal bonus, with image and text embeddings from a compatible CLIP configuration and a clearly defined cross-modal retrieval task.
- Verify each model's exact version, tokenizer, effective input limit, pooling, normalization, query formatting, and output dimension before selecting chunk limits or indexing.
- Use the selected model's tokenizer to size chunks, with room for any required query/document prefixes or special tokens. Preserve original chunk text and source metadata alongside vectors.
- Keep indexing and query embeddings compatible within each collection: same intended model family/version and processing configuration. Record configuration so a changed model triggers deliberate re-embedding rather than mixed vectors.

### Failure cases and checks

| Failure | Detection or mitigation |
| --- | --- |
| Silent input truncation omits a warning or instruction | Compare chunk token counts against the effective model limit and test the credential warning case. |
| Incompatible models, dimensions, or query/document settings are mixed | Record index configuration; check dimension/configuration at ingestion and query time; rebuild when it changes. |
| Oversized chunks dilute a topic | Compare retrieval on section-size alternatives and inspect top results. |
| Semantically close text is factually wrong or irrelevant to the actual question | Evaluate relevance, faithfulness, and correctness separately with source inspection. |
| A higher-dimensional candidate is assumed better | Compare measured retrieval quality, latency, and storage before selection. |
| Zero or nonfinite vectors break normalization/search | Assert expected dimensions, finite values, and nonzero norm where normalization is required. |

### Stage 4 completion criteria and pending decisions

The learning record now covers embeddings and their mathematics. The understanding check remains open. For the eventual implementation, verify expected dimensions and finite values, prevent unintended truncation, show relevant retrieval on representative questions, document the complete embedding pipeline, estimate raw vector storage, and justify the final model from measured results. Final text model, chunk size/overlap, normalization, distance metric, multimodal collection design, and retrieval evaluation results remain **open**.
