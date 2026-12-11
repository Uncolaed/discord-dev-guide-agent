from dataclasses import dataclass

import pytest

from ingest.chunk import chunk_document, split_sections
from ingest.mdx import clean


@dataclass
class Doc:
    source_path: str = "developers/activities/x.mdx"
    title: str = "X"
    body: str = ""


def words(text: str) -> int:
    return len(text.split())


BODY = """# Title

Intro paragraph about activities.

## Networking

First paragraph about URLs.

Second paragraph about mapping.

```js
// blank lines stay inside the fence


const x = 1;
```

## Layout

Layout text.
"""


def test_sections_follow_heading_hierarchy():
    sections = split_sections(BODY)
    paths = [section.heading_path for section in sections]
    assert paths == [("Title",), ("Title", "Networking"), ("Title", "Layout")]


def test_heading_inside_fence_is_not_a_heading():
    body = "# A\n\n```md\n# not a heading\n```\n"
    sections = split_sections(body)
    assert len(sections) == 1


def test_chunks_never_exceed_budget():
    doc = Doc(body=BODY)
    chunks = chunk_document(doc, max_tokens=20, overlap=5, count=words)
    assert chunks
    assert max(chunk.n_tokens for chunk in chunks) <= 20


def test_code_fence_is_never_broken():
    doc = Doc(body=BODY)
    for chunk in chunk_document(doc, max_tokens=12, overlap=0, count=words):
        assert chunk.text.count("```") % 2 == 0, chunk.text


def test_overlap_never_starts_inside_a_code_fence():
    body = "# A\n\n" + "\n\n".join(
        f"Paragraph {i} padding the section out with several words." for i in range(10)
    ) + "\n\n```bash\ncp example.env .env\n```\n\n" + "\n\n".join(
        f"Trailing paragraph {i} with more words to force a split." for i in range(10)
    )
    for chunk in chunk_document(Doc(body=body), max_tokens=40, overlap=15, count=words):
        assert chunk.text.count("```") % 2 == 0, chunk.text


def test_overlap_repeats_previous_words_and_keeps_budget():
    long = "# A\n\n" + "\n\n".join(f"Paragraph {i} with several words in it." for i in range(12))
    chunks = chunk_document(Doc(body=long), max_tokens=20, overlap=6, count=words)
    assert len(chunks) > 1
    assert all(chunk.n_tokens <= 20 for chunk in chunks)
    first_tail = " ".join(chunks[0].text.split()[-5:])
    assert first_tail in chunks[1].text


def test_chunk_ids_are_stable_and_content_derived():
    first = chunk_document(Doc(body=BODY), max_tokens=50, overlap=0, count=words)
    second = chunk_document(Doc(body=BODY), max_tokens=50, overlap=0, count=words)
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]

    changed = chunk_document(Doc(body=BODY.replace("Layout text.", "Different text.")), max_tokens=50, overlap=0, count=words)
    assert {c.chunk_id for c in first} != {c.chunk_id for c in changed}


def test_fragment_keeps_heading_ancestry():
    long = "# A\n\n## B\n\n" + "\n\n".join(f"Sentence {i} of the body." for i in range(10))
    chunks = chunk_document(Doc(body=long), max_tokens=10, overlap=0, count=words)
    tail = [c for c in chunks if not c.text.lstrip().startswith("#")]
    assert tail
    assert all(c.text.startswith("X > A > B") for c in tail)


def test_heading_only_sections_are_dropped():
    body = "# A\n\n## Empty\n\n## Real\n\nSome content here.\n"
    chunks = chunk_document(Doc(body=body), max_tokens=50, overlap=0, count=words)
    assert chunks
    assert all("Some content here." in chunk.text for chunk in chunks)


def test_overlap_must_be_smaller_than_budget():
    with pytest.raises(ValueError):
        chunk_document(Doc(body=BODY), max_tokens=10, overlap=10, count=words)


CORPUS = __import__("pathlib").Path(__file__).resolve().parents[1] / "data" / "discord-api-docs"


@pytest.mark.skipif(not CORPUS.exists(), reason="corpus not cloned")
def test_security_warning_stays_with_the_env_variables():
    """.env values and the "never commit credentials" warning must share a chunk."""

    path = CORPUS / "developers/tutorials/configuring-app-metadata-for-linked-roles.mdx"
    doc = clean(path.read_text(encoding="utf-8"), "developers/tutorials/configuring-app-metadata-for-linked-roles.mdx")
    chunks = chunk_document(doc)
    together = [
        chunk
        for chunk in chunks
        if "DISCORD_CLIENT_SECRET" in chunk.text and "never check any credentials" in chunk.text
    ]
    assert together, [c.text[:80] for c in chunks if "DISCORD_CLIENT_SECRET" in c.text]
    assert together[0].n_tokens <= 400
