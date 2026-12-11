"""M8/M10 evidence: draw the compiled graph, plus a text rendering for the README."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agent.graph import build_agent


class _Dummy:
    """Stands in for the chat model: the diagram only needs the topology."""

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages, **kwargs):
        raise RuntimeError("diagram only")


def main() -> None:
    graph = build_agent(_Dummy()).get_graph()
    artifacts = ROOT / "artifacts"
    (artifacts / "graph.mmd").write_text(graph.draw_mermaid())
    print(graph.draw_mermaid())

    png = artifacts / "graph.png"
    try:
        png.write_bytes(graph.draw_mermaid_png())
        print(f"wrote {png.relative_to(ROOT)}")
    except Exception as error:  # noqa: BLE001 - offline or missing renderer
        print(f"png skipped: {type(error).__name__}: {error}")


if __name__ == "__main__":
    main()
