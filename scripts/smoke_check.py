"""M0 smoke check: the environment can import what every milestone needs."""

import importlib.metadata as md
import platform
import sys

CHECKS = [
    "langgraph",
    "langchain-core",
    "langchain-text-splitters",
    "chromadb",
    "sentence-transformers",
    "torch",
    "python-dotenv",
    "pytest",
]


def main() -> None:
    print(f"python  {platform.python_version()}  ({sys.executable})")
    for name in CHECKS:
        print(f"{name:26} {md.version(name)}")

    import chromadb
    import torch
    from langgraph.graph import StateGraph
    from langgraph.prebuilt import ToolNode

    print(f"cuda    available={torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"        {torch.cuda.get_device_name(0)}")

    # Chroma's default embedding function needs onnxruntime; we supply our own,
    # so only the local persistent client matters here.
    client = chromadb.EphemeralClient()
    col = client.create_collection("smoke", metadata={"hnsw:space": "cosine"})
    col.add(ids=["a", "b"], embeddings=[[1.0, 0.0], [0.0, 1.0]], documents=["x", "y"])
    hits = col.query(query_embeddings=[[1.0, 0.0]], n_results=1)
    assert hits["ids"][0] == ["a"], hits
    assert hits["distances"][0][0] < 1e-6, hits
    print("chroma  cosine distance smoke passed")

    g = StateGraph(dict)
    g.add_node("agent", lambda s: s)
    g.set_entry_point("agent")
    g.compile()
    assert ToolNode is not None
    print("langgraph compile smoke passed")


if __name__ == "__main__":
    main()
