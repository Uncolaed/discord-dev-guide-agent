"""Record the Discord docs corpus boundary for the build.

Primary corpus is what the quiz mandates (Activities guides + tutorials).
Supplementary files are indexed too, tagged as such, because two quiz sample
questions are only answerable from them; see README "Corpus scope".
"""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data" / "discord-api-docs"
OUT = ROOT / "data" / "manifest.json"

PRIMARY = [
    ("developers/activities/**/*.mdx", "activity guides"),
    ("developers/tutorials/*.mdx", "official tutorials"),
]
SUPPLEMENTARY = [
    ("developers/events/gateway.mdx", "Gateway close codes: 'Invalid Shard'"),
    ("developers/topics/opcodes-and-status-codes.mdx", "numeric close/op codes"),
]


def files(pattern: str) -> list[dict]:
    return [
        {"path": p.relative_to(CORPUS).as_posix(), "bytes": p.stat().st_size}
        for p in sorted(CORPUS.glob(pattern))
    ]


def main() -> None:
    git = ["git", "-C", str(CORPUS)]
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    committed_at = subprocess.run([*git, "show", "-s", "--format=%cI", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()

    primary = {p: files(p) for p, _ in PRIMARY}
    supplementary = {p: files(p) for p, _ in SUPPLEMENTARY}

    manifest = {
        "source_repo": "https://github.com/discord/discord-api-docs",
        "commit": commit,
        "commit_date": committed_at,
        "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "primary": {
            "note": "Mandated by the lab quiz",
            "patterns": [{"glob": p, "kind": k, "files": primary[p]} for p, k in PRIMARY],
            "file_count": sum(len(v) for v in primary.values()),
        },
        "supplementary": {
            "note": "Indexed and tagged separately; outside the quiz corpus but required "
                    "to answer the Gateway sample question",
            "patterns": [{"glob": p, "kind": k, "files": supplementary[p]} for p, k in SUPPLEMENTARY],
            "file_count": sum(len(v) for v in supplementary.values()),
        },
    }
    manifest["total_file_count"] = manifest["primary"]["file_count"] + manifest["supplementary"]["file_count"]

    OUT.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{OUT.relative_to(ROOT)}: {manifest['total_file_count']} files @ {commit[:12]}")


if __name__ == "__main__":
    main()
