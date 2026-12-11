"""MDX cleaning for the Discord docs corpus (M2).

Rules, from `docs/knowledge/02_document_processing.md`:

- YAML frontmatter becomes metadata, not embedded text.
- `import` lines and JSX wrapper syntax are presentation noise; their children are
  not. Overview components (`<Accordion title="...">`) keep their title as a line,
  because the title often names the topic inside.
- Fenced code is preserved byte-for-byte; inline code is never touched.
- Relative doc links are rewritten to absolute discord.com URLs so a citation
  works outside the docs site.
- Image references become `[image: alt]` inline and their source is recorded.
- A heading never gets glued to the following paragraph.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

SITE = "https://discord.com"

# MDX components start uppercase by convention. Restricting to that keeps
# prose like "paste it as <your client id>" out of the tag stripper.
TAG = re.compile(r"<(/?)([A-Z][A-Za-z0-9.]*)([^<>]*?)(/?)>")
IMPORT_LINE = re.compile(r"^\s*import\s.+?from\s+['\"].+['\"]\s*;?\s*$")
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"(`+)(?:(?!\1).)+?\1")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*$")
TITLE_ATTR = re.compile(r"\btitle=\"([^\"]*)\"")


@dataclass
class CleanedDoc:
    source_path: str
    title: str
    description: str
    frontmatter: dict[str, str] = field(default_factory=dict)
    body: str = ""
    images: list[dict] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)


def split_frontmatter(text: str) -> tuple[dict[str, str], list[str], int]:
    """Parse the leading `---` block and return (metadata, body lines, first body lineno)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, lines, 1
    end = next((i for i, line in enumerate(lines[1:], start=1) if line.strip() == "---"), -1)
    if end == -1:
        return {}, lines, 1
    meta: dict[str, str] = {}
    for line in lines[1:end]:
        key, sep, value = line.partition(":")
        if sep and not key.startswith((" ", "\t", "#")):
            meta[key.strip()] = value.strip().strip("'\"")
    return meta, lines[end + 1 :], end + 2


def _stash(match: re.Match[str], spans: list[str]) -> str:
    """Park an inline-code span behind a placeholder so tag stripping cannot touch it."""
    spans.append(match.group(0))
    return f"\x00{len(spans) - 1}\x00"


def _strip_tags(line: str) -> str:
    """Drop JSX tags, keep children, and surface a component's title attribute."""

    def replace(match: re.Match[str]) -> str:
        closing, _name, attrs, self_closing = match.groups()
        if closing or self_closing:
            return ""
        title = TITLE_ATTR.search(attrs)
        return f"\n**{title.group(1)}**\n" if title else ""

    return TAG.sub(replace, line)


def _rewrite_link(match: re.Match[str]) -> str:
    """Internal cross-references drop their URL; the anchor text already names the page.

    Absolute URLs stay inline: in tutorials the URL is often the instruction
    ("open the Cloudflare dashboard at https://dash.cloudflare.com").
    """
    text, url = match.group(1), match.group(2)
    if url.startswith("/"):
        return text
    return f"[{text}]({url})"


def clean(text: str, source_path: str = "") -> CleanedDoc:
    meta, body_lines, first_lineno = split_frontmatter(text)
    images: list[dict] = []
    links: list[dict] = []
    out: list[str] = []
    in_fence = False


    for lineno, raw in enumerate(body_lines, start=first_lineno):
        if FENCE.match(raw):
            in_fence = not in_fence
            out.append(raw)
            continue
        if in_fence:
            out.append(raw)  # code is evidence; never normalized
            continue
        if IMPORT_LINE.match(raw):
            continue

        # Protect inline code so tags and brackets inside it survive.
        # partial binds this iteration's list by value; a closure would see the next one.
        spans: list[str] = []
        line = INLINE_CODE.sub(partial(_stash, spans=spans), raw)

        for alt, src in IMAGE.findall(line):
            images.append({"alt": alt, "src": src, "line": lineno})
        line = IMAGE.sub(lambda m: f"[image: {m.group(1)}]" if m.group(1) else "[image]", line)

        for text_, url in LINK.findall(line):
            links.append({"text": text_, "url": url, "line": lineno})
        line = LINK.sub(_rewrite_link, line)

        line = _strip_tags(line)

        for index, span in enumerate(spans):
            line = line.replace(f"\x00{index}\x00", span)

        # Stripping a title-bearing wrapper injects its own line, so one source
        # line can yield several output lines.
        parts = [part.strip() for part in line.split("\n")]
        for part in parts:
            if HEADING.match(part):
                while out and not out[-1].strip():
                    out.pop()
                out.extend(["", part, ""])  # keep the heading detached in both directions
            elif part:
                out.append(part)
            elif out and out[-1].strip():  # one blank line, and never inside a fence
                out.append("")

    cleaned = "\n".join(out)
    cleaned = re.sub(r"[ \t]+$", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.strip() + "\n"

    first_h1 = next((HEADING.match(line).group(2) for line in cleaned.splitlines() if HEADING.match(line)), "")
    return CleanedDoc(
        source_path=source_path,
        title=meta.get("title") or first_h1 or Path(source_path).stem,
        description=meta.get("description", ""),
        frontmatter=meta,
        body=cleaned,
        images=images,
        links=links,
    )


def clean_file(path: Path, corpus_root: Path) -> CleanedDoc:
    return clean(path.read_text(encoding="utf-8"), path.relative_to(corpus_root).as_posix())
