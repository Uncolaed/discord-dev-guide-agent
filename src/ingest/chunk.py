"""Structure-aware chunking for the Discord docs (M3).

Sections come from headings, so a chunk never spans two topics. Only sections
larger than the token budget are split further, and they split on block
boundaries first: paragraphs, then lines, then sentences, then tokens. Fenced
code is one block and is never cut by the blank-line rule.

Every chunk carries its heading path, source path and a content-derived ID, so a
re-ingest can replace stale chunks instead of duplicating them.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache

FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*$")
SENTENCE = re.compile(r"(?<=[.!?])\s+")

Counter = Callable[[str], int]


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source_path: str
    source: str  # "primary" | "supplementary"
    title: str
    heading_path: tuple[str, ...]
    ordinal: int
    text: str
    n_tokens: int

    def metadata(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "source_path": self.source_path,
            "source": self.source,
            "title": self.title,
            "heading_path": list(self.heading_path),
            "ordinal": self.ordinal,
            "n_tokens": self.n_tokens,
        }


@cache
def bge_counter() -> object:
    """Tokenizer of the embedding model; sizes must be measured with it, not with characters."""
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")


def token_count(text: str) -> int:
    return len(bge_counter()(text, truncation=False)["input_ids"])


@dataclass(frozen=True)
class Section:
    heading_path: tuple[str, ...]
    lines: tuple[str, ...]


def split_sections(body: str) -> list[Section]:
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    current: list[str] = []
    in_fence = False

    def flush() -> None:
        # A section that is only heading lines is not a passage. Its children keep
        # the ancestry through the heading stack, so dropping it loses nothing.
        content = [line for line in current if line.strip() and not HEADING.match(line)]
        if content:
            sections.append(Section(tuple(title for _, title in stack), tuple(current)))
        current.clear()

    for line in body.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if match:
            flush()
            level = len(match.group(1))
            stack = [(lv, title) for lv, title in stack if lv < level]
            stack.append((level, match.group(2).strip()))
        current.append(line)
    flush()
    return sections


def _blocks(lines: Iterable[str]) -> list[str]:
    """Blank-line separated blocks, except inside a fence."""
    blocks: list[str] = []
    current: list[str] = []
    in_fence = False
    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
        if not in_fence and not line.strip():
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _token_slice(text: str, budget: int, count: Counter) -> list[str]:
    """Last resort: cut on token boundaries using the model's own vocabulary."""
    tokenizer = bge_counter()
    ids = tokenizer(text, truncation=False)["input_ids"]
    return [tokenizer.decode(ids[i : i + budget], skip_special_tokens=True) for i in range(0, len(ids), budget)]


def _slice_fence(text: str, budget: int, count: Counter) -> list[str]:
    """A code block bigger than the budget: slice by lines, reopen the fence in each piece."""
    lines = text.strip().splitlines()
    opening, closing = lines[0], lines[-1]
    body = lines[1:-1]
    pieces: list[str] = []
    current: list[str] = []
    for line in body:
        candidate = "\n".join(current + [line])
        if current and count(f"{opening}\n{candidate}\n{closing}") > budget:
            pieces.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        pieces.append(current)
    return [f"{opening}\n" + "\n".join(piece) + f"\n{closing}" for piece in pieces]


def _split_oversized(text: str, budget: int, count: Counter) -> list[str]:
    """Blocks first, then lines, then sentences, then tokens.

    The chosen separator's parts are re-packed, not returned one by one: emitting
    every sentence separately produced ~20-word chunks for any long paragraph.
    """
    blocks = _blocks(text.splitlines())
    if len(blocks) > 1:
        return _pack(blocks, budget, 0, count)

    stripped = text.strip()
    if stripped.startswith("```") and stripped.count("```") % 2 == 0 and count(stripped) > budget:
        return _slice_fence(stripped, budget, count)

    for separator in ("\n", SENTENCE):
        parts = [part for part in _resplit(stripped, separator) if part.strip()]
        if len(parts) > 1 and max(count(part) for part in parts) < count(text):
            return _pack(parts, budget, 0, count)
    return _token_slice(text, budget, count)


def _resplit(text: str, separator) -> list[str]:
    if separator == SENTENCE:
        return SENTENCE.split(text)
    if separator == "\n":
        return text.split("\n")
    return text.split("\n\n")


def _tail(text: str, overlap: int, count: Counter) -> str:
    """Largest line-aligned suffix of `text` within `overlap` tokens that is fence-balanced.

    Word-level slicing let the overlap start inside a fenced code block, leaving
    the opening ``` behind in the previous chunk and stranding code in this one.
    """
    lines = text.splitlines(keepends=True)
    for start in range(len(lines)):
        candidate = "".join(lines[start:]).strip()
        if not candidate:
            continue
        if count(candidate) <= overlap and candidate.count("```") % 2 == 0 and candidate.count("~~~") % 2 == 0:
            return candidate
    return ""


def _pack(blocks: list[str], budget: int, overlap: int, count: Counter) -> list[str]:
    """Greedy block packing with a carried overlap, so every piece stays within budget."""
    pieces: list[str] = []
    current = ""
    for block in blocks:
        if count(block) > budget:
            if current:
                pieces.append(current)
                current = ""
            pieces.extend(_split_oversized(block, budget, count))
            continue
        candidate = f"{current}\n\n{block}" if current else block
        if current and count(candidate) > budget:
            pieces.append(current)
            carry = _tail(current, overlap, count) if overlap else ""
            current = f"{carry}\n\n{block}".strip() if carry else block
            if count(current) > budget:  # overlap must never push content out
                current = block
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _emit(merged: list[Section], pending: list[Section], parent: tuple[str, ...]) -> None:
    """Append the pending siblings as one section, or the single one untouched."""
    if len(pending) == 1:
        merged.append(pending[0])  # keep the precise heading path
    elif pending:
        merged.append(Section(parent, tuple(line for member in pending for line in member.lines)))


def _merge_small_siblings(sections: list[Section], min_tokens: int, count: Counter) -> list[Section]:
    """Group siblings under one parent until the group reaches `min_tokens`.

    The corpus is step-by-step, so most sections are a few lines. Indexing each
    one alone gives a median chunk of ~24 tokens, which retrieves poorly and
    loses the surrounding steps. The child headings survive as lines inside the
    merged text; only `heading_path` moves up to the shared parent.
    """
    merged: list[Section] = []
    index = 0
    while index < len(sections):
        parent = sections[index].heading_path[:-1]
        group: list[Section] = []
        while index < len(sections) and sections[index].heading_path[:-1] == parent:
            group.append(sections[index])
            index += 1

        pending: list[Section] = []
        for section in group:
            pending.append(section)
            if count("\n\n".join(line for member in pending for line in member.lines)) >= min_tokens:
                _emit(merged, pending, parent)
                pending.clear()
        _emit(merged, pending, parent)
        pending.clear()
    return merged


def chunk_document(
    doc,
    *,
    source: str = "primary",
    max_tokens: int = 400,
    overlap: int = 60,
    min_tokens: int = 200,
    count: Counter = token_count,
) -> list[Chunk]:
    if not 0 <= overlap < max_tokens:
        raise ValueError("require 0 <= overlap < max_tokens")

    chunks: list[Chunk] = []
    sections = split_sections(doc.body)
    if min_tokens > 0:
        sections = _merge_small_siblings(sections, min_tokens, count)
    for section in sections:
        # A fragment cut out of its document still has to say which tutorial it
        # belongs to: 'Running your app' alone never matches a "Linked Roles" query.
        breadcrumbs = list(section.heading_path) or [doc.title]
        if breadcrumbs[0].lower() != doc.title.lower():
            breadcrumbs.insert(0, doc.title)
        prefix = " > ".join(breadcrumbs) + "\n\n"
        heading = " > ".join(section.heading_path) or doc.title
        # The breadcrumb is added to fragments below, so it must fit inside the budget.
        budget = max_tokens - count(prefix)
        if budget < 1:
            raise ValueError(f"max_tokens={max_tokens} leaves no room for the heading prefix {prefix!r}")
        pieces = _pack(_blocks(section.lines), budget, overlap, count)
        for piece in pieces:
            first_line = piece.lstrip().splitlines()[0] if piece.strip() else ""
            already_titled = first_line.startswith("# ") and doc.title.lower() in first_line.lower()
            text = piece if already_titled else prefix + piece
            digest = hashlib.sha1(f"{doc.source_path}|{heading}|{text}".encode()).hexdigest()[:12]
            chunks.append(
                Chunk(
                    chunk_id=f"{digest}-{len(chunks):03d}",
                    source_path=doc.source_path,
                    source=source,
                    title=doc.title,
                    heading_path=section.heading_path or (doc.title,),
                    ordinal=len(chunks),
                    text=text.strip(),
                    n_tokens=count(text),
                )
            )
    return chunks
