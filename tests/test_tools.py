from datetime import UTC, datetime

import pytest

from agent.tools import (
    MAX_QUERY_CHARS,
    get_discord_status,
    get_time,
    search_discord_docs,
)


class TestGetTime:
    def test_default_is_utc(self):
        result = get_time()
        assert result["timezone"] == "UTC"
        assert result["utc_offset"] == "+00:00"
        assert "T" in result["datetime"]

    def test_named_zone_has_the_right_offset(self):
        result = get_time("Europe/Berlin")
        assert result["timezone"] == "Europe/Berlin"
        assert result["utc_offset"] in {"+01:00", "+02:00"}

    def test_invalid_zone_is_reported_not_raised(self):
        result = get_time("Mars/Olympus_Mons")
        assert "error" in result
        assert "IANA" in result["error"]
        assert "date" not in result

    def test_midnight_rollover_changes_the_date(self):
        # 23:30 UTC is already the next day in Tokyo.
        instant = datetime(2026, 3, 10, 23, 30, tzinfo=UTC)
        utc = get_time("UTC", now=instant)
        tokyo = get_time("Asia/Tokyo", now=instant)
        assert utc["date"] == "2026-03-10"
        assert tokyo["date"] == "2026-03-11"
        assert tokyo["time"] == "08:30:00"

    def test_daylight_saving_is_handled_by_the_zone(self):
        winter = get_time("Europe/Berlin", now=datetime(2026, 1, 15, 12, tzinfo=UTC))
        summer = get_time("Europe/Berlin", now=datetime(2026, 7, 15, 12, tzinfo=UTC))
        assert winter["utc_offset"] == "+01:00"
        assert summer["utc_offset"] == "+02:00"

    def test_blank_timezone_falls_back_to_utc(self):
        assert get_time("   ")["timezone"] == "UTC"


@pytest.mark.skipif(
    not (__import__("pathlib").Path(__file__).resolve().parents[1] / "data/chroma").exists(),
    reason="index not built",
)
class TestSearchDiscordDocs:
    def test_returns_ranked_results_with_provenance(self):
        result = search_discord_docs("Content Security Policy blocked external backend", k=5)
        assert result["metric"] == "cosine_distance"
        assert result["ranking"] == "lower_is_better"
        assert result["count"] == 5
        first = result["results"][0]
        assert {"chunk_id", "distance", "source", "path", "heading", "text"} <= set(first)
        distances = [hit["distance"] for hit in result["results"]]
        assert distances == sorted(distances), "results must be ordered by ascending distance"

    def test_empty_query_is_rejected(self):
        assert "error" in search_discord_docs("   ")

    def test_overlong_query_is_rejected(self):
        result = search_discord_docs("x" * (MAX_QUERY_CHARS + 1))
        assert "error" in result

    def test_k_is_bounded(self):
        assert "error" in search_discord_docs("csp", k=0)
        assert "error" in search_discord_docs("csp", k=1000)

    def test_supplementary_chunks_are_identifiable(self):
        result = search_discord_docs("Invalid Shard gateway close code", k=10)
        sources = {hit["source"] for hit in result["results"]}
        assert sources <= {"primary", "supplementary"}
        assert "supplementary" in sources


def test_empty_index_returns_an_actionable_error(monkeypatch):
    """A fresh clone has no index; silence there looks like "the docs don't say"."""

    class EmptyIndex:
        def count(self):
            return 0

        def search(self, *args, **kwargs):
            raise AssertionError("an empty index must not be searched")

    monkeypatch.setattr("agent.tools._index", lambda: EmptyIndex())
    result = search_discord_docs("csp")
    assert "error" in result
    assert "build" in result["fix"]


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, *args):
        import json

        return json.dumps(self._payload)


def _feed(payload):
    return lambda *args, **kwargs: _FakeResponse(payload)


def test_status_parses_the_feed(monkeypatch):
    from agent import tools

    tools._status_cache = None
    monkeypatch.setattr(
        "agent.tools.urlopen",
        _feed({"status": {"indicator": "minor", "description": "Partially Degraded"},
               "page": {"updated_at": "2026-12-10T18:00:00Z"}}),
    )
    result = get_discord_status()
    assert result["indicator"] == "minor"
    assert result["source"] == "discordstatus.com"
    assert result["live"] is True
    assert result["cached"] is False


def test_status_failure_is_returned_not_raised(monkeypatch):
    from agent import tools

    tools._status_cache = None

    def boom(*args, **kwargs):
        raise OSError("no route to host")

    monkeypatch.setattr("agent.tools.urlopen", boom)
    result = get_discord_status()
    assert "error" in result
    assert "fix" in result


def test_status_is_cached_for_the_ttl(monkeypatch):
    from agent import tools

    tools._status_cache = None
    calls = {"n": 0}

    def counting(*args, **kwargs):
        calls["n"] += 1
        return _FakeResponse({"status": {"indicator": "none", "description": "All Systems Operational"},
                              "page": {"updated_at": "now"}})

    monkeypatch.setattr("agent.tools.urlopen", counting)
    get_discord_status()
    second = get_discord_status()
    assert calls["n"] == 1
    assert second["cached"] is True
