"""python -m tools.callgraph PACKAGE CONFIG OUT_DIR"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from tools.callgraph.bands import bands_svg
from tools.callgraph.config import load_config
from tools.callgraph.graph import build_graph
from tools.callgraph.metrics import measure
from tools.callgraph.render import functions_dot, modules_dot


def main(package: str, config_path: str, out_dir: str) -> None:
    out = Path(out_dir)
    config = load_config(Path(config_path))
    graph = build_graph(Path(package), config)
    for name, render in (("functions", functions_dot), ("modules", modules_dot)):
        dot = out / f"{name}.dot"
        dot.write_text(render(graph, config))
        subprocess.run(["dot", "-Tsvg", dot, "-o", dot.with_suffix(".svg")], check=True)
    (out / "bands.svg").write_text(bands_svg(graph, config))
    metrics = measure(graph, config)
    (out / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(metrics, indent=2, ensure_ascii=False))
    print("unresolved:", sorted(graph.unresolved), file=sys.stderr)


if __name__ == "__main__":
    main(*sys.argv[1:])
