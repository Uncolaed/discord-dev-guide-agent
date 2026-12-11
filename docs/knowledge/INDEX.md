# Background notes

Optional reading on the concepts this project uses: retrieval, embeddings, similarity,
vector stores, LangGraph, time handling and evaluation. Nothing here is required to run
the agent; the README is the reference for what was chosen and why.

| Topic | Note |
| --- | --- |
| LLM, attention, RAG pipelines | [01_llm_and_rag.md](01_llm_and_rag.md) |
| MDX cleaning, chunkers, overlap math, metadata, credential warning | [02_document_processing.md](02_document_processing.md) |
| Embedding pipeline, contrastive loss, model candidates | [03_embeddings.md](03_embeddings.md) |
| Cosine, L1/L2, normalization, retrieval ranking | [04_similarity_math.md](04_similarity_math.md) |
| Flat/HNSW/IVF/PQ and vector databases | [05_vector_databases.md](05_vector_databases.md) |
| LangGraph state, routing, tool calls | [06_langgraph.md](06_langgraph.md) |
| Checkpointing, query rewriting, IANA time | [07_memory_and_time.md](07_memory_and_time.md) |
| Ground truth, P/R/F1/MRR/NDCG, traces | [08_testing_and_evaluation.md](08_testing_and_evaluation.md) |
