"""The two tools from the assignment: `search_discord_docs` and `get_time` (M7).

Both return plain dicts so the graph layer can hand them to the model as tool
results, and so tests can assert on structure instead of prose. Failures are
returned, not raised: a model can read `{"error": ...}` and recover, while an
exception only kills the turn.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from functools import cache
from urllib.error import HTTPError, URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_QUERY_CHARS = 500
STATUS_URL = "https://discordstatus.com/api/v2/status.json"
STATUS_TTL = 30  # seconds: one public endpoint, one user, no need to hammer it
DEFAULT_K = 5  # k=10 costs ~2x the prompt for one extra labelled answer (M6)
MAX_K = 25


@cache
def _index():
    from ingest.store import DocsIndex

    return DocsIndex()


@cache
def _embedder():
    from ingest.embed import Embedder

    return Embedder()


def warmup() -> float:
    """Load the embedding model and open the index before the first question.

    Both are lazy, so the first search pays ~3.7s of model loading. Doing it at
    startup moves that cost to where the user expects a pause.
    """
    import time

    started = time.perf_counter()
    _embedder()
    _index()
    return time.perf_counter() - started


def search_discord_docs(query: str, k: int = DEFAULT_K) -> dict:
    """Semantic search over the Discord Activities and tutorial docs.

    Returns the retrieved passages with their source and cosine distance.
    Distance, not similarity: 0 means identical, so lower is better.
    """
    if not isinstance(query, str) or not query.strip():
        return {"error": "query must be a non-empty string"}

    cleaned = query.strip()
    if len(cleaned) > MAX_QUERY_CHARS:
        return {"error": f"query is {len(cleaned)} characters; limit is {MAX_QUERY_CHARS}"}
    if not 1 <= k <= MAX_K:
        return {"error": f"k must be between 1 and {MAX_K}"}

    index = _index()
    if index.count() == 0:
        return {
            "error": "the documentation index is empty",
            "fix": "run scripts/build_all.sh (or scripts/build_index.py) before asking questions",
        }
    hits = index.search(_embedder().encode_query(cleaned), k=k)
    return {
        "query": cleaned,
        "metric": "cosine_distance",
        "ranking": "lower_is_better",
        "count": len(hits),
        "results": [
            {
                "chunk_id": hit.chunk_id,
                "distance": round(hit.distance, 4),
                "source": hit.metadata["source"],
                "path": hit.metadata["source_path"],
                "heading": hit.metadata["heading_path"],
                "text": hit.text,
            }
            for hit in hits
        ],
    }


def get_time(timezone: str = "UTC", now: datetime | None = None) -> dict:
    """Current date and time in an IANA timezone.

    `now` exists for deterministic tests; callers pass nothing.
    """
    name = (timezone or "UTC").strip() or "UTC"
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return {"error": f"unknown timezone {name!r}; expected an IANA name such as 'Europe/Berlin'"}

    current = (now or datetime.now(UTC)).astimezone(zone)
    offset = current.utcoffset()
    return {
        "timezone": name,
        "date": current.date().isoformat(),
        "time": current.strftime("%H:%M:%S"),
        "datetime": current.isoformat(),
        "utc_offset": f"{int(offset.total_seconds() // 3600):+03d}:{abs(int(offset.total_seconds() % 3600 // 60)):02d}",
        "weekday": current.strftime("%A"),
    }


_status_cache: tuple[float, dict] | None = None


def get_discord_status() -> dict:
    """Live Discord platform status from discordstatus.com.

    This is not documentation. The payload says so, so the model cannot present a
    live status reading as something the docs said.
    """
    global _status_cache
    now = time.time()
    if _status_cache and now - _status_cache[0] < STATUS_TTL:
        return {**_status_cache[1], "cached": True}

    try:
        with urlopen(STATUS_URL, timeout=10) as response:
            body = json.load(response)
        status = body["status"]
        result = {
            "source": "discordstatus.com",
            "live": True,
            "indicator": status["indicator"],
            "description": status["description"],
            "updated_at": body["page"]["updated_at"],
            "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "cached": False,
        }
    except (URLError, HTTPError, TimeoutError, OSError) as error:
        return {
            "error": f"could not reach discordstatus.com: {error}",
            "fix": "the status feed is external; retry shortly or answer without it",
        }
    except (KeyError, ValueError) as error:
        return {"error": f"unexpected status payload: {error!r}", "fix": "retry shortly"}

    _status_cache = (now, result)
    return result
