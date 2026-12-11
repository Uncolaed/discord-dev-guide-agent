# LLMs and RAG

**Purpose:** Foundations of language modeling, attention, indexing, and retrieval.  
**Relevant concepts:** llms and rag.  
**Read when:** working on M4–M8; use only the relevant section.  
**Related milestones:** M4–M8.  

> Background notes on the concepts this project uses. Current requirements and decisions live in the README.

## 3. LLM, agent, and RAG foundations

An LLM predicts a next token from preceding tokens and its current context:

\[
P(t_n\mid t_1,t_2,\ldots,t_{n-1}).
\]

This produces plausible text; plausibility alone does not establish factual correctness. An ordinary LLM uses learned parameters **and** information placed in the current prompt. RAG retrieves external material and adds it to that context; it does not retrain or change the model weights. In simplified notation, answering changes from \(P(\text{answer}\mid\text{question})\) to \(P(\text{answer}\mid\text{question},\text{retrieved context})\). An agent adds a decision loop: it can decide whether to call `search_discord_docs` or `get_time`, inspect tool results, and continue.

**Indexing pipeline, on initial ingest and document updates:** MDX sources → meaning-preserving cleaning → chunks plus metadata → embeddings → searchable store. **Question pipeline, per query:** question → query embedding/search → selected source chunks → augmented prompt → answer with source attribution. Retrieval runs per question; full corpus processing should not.

Embedding models map text to vectors, \(f(\text{text})=\vec v\), so semantically related questions and passages can be found even when they use different words. Keyword retrieval can be useful for exact strings and error codes. Hybrid keyword plus vector retrieval is an option to evaluate, not a current requirement or decision.

Evaluate three separate properties: **faithfulness** (the answer reflects the retrieved text), **relevance** (it addresses the question), and **correctness** (its factual claims are true). A faithful answer to an irrelevant retrieved passage can still be unhelpful; an answer grounded in an incorrect document can still be wrong. When evidence is missing, the agent should say so.

### Why retrieve a subset?

The discussion used a hypothetical corpus of 200 documents × 3,000 tokens = 600,000 tokens. Sending it all with every question can exceed the context window, raise latency/cost, and add distractors. Standard dense self-attention is

\[
\operatorname{Attention}(Q,K,V)=\operatorname{softmax}\!\left(\frac{QK^T}{\sqrt{d_k}}\right)V.
\]

The attention score matrix has \(n\times n\) entries for \(n\) tokens, giving approximately \(O(n^2)\) pairwise work/memory in the simple dense case. Doubling \(n\) makes that matrix four times as large. This is an intuition for limiting context, **not** an estimate of end-to-end model cost; modern implementations may optimize attention.
