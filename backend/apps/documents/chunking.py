"""Split extracted text into citable chunks (the unit of search and of RAG).

Deliberately simple, so you can read it in five minutes and improve it:

1. Each page is cut into BLOCKS: a heading, a table or a paragraph.
2. Blocks are packed into a chunk until it holds about `TARGET_WORDS` words.
   A heading always starts a new chunk, so a chunk never straddles two sections.
3. Every chunk remembers the heading path it sits under ("1. Intro > 1.2 Scope")
   and the pages it spans, which is what lets the agent cite "Title, p. 12".

Tokens are APPROXIMATED from words (x 1.3). That is good enough to size chunks;
use your embedding model's tokenizer if you need exact counts.

No overlap between chunks, no sentence-aware splitting: both are classic
improvements for the RAG exercise.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from apps.documents.extraction import Page
from apps.documents.models import DocumentChunk

TARGET_WORDS = 180  # a chunk is closed once it reaches this size...
MAX_WORDS = 260  # ...and a single paragraph longer than this is cut in windows
TOKENS_PER_WORD = 1.3

MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(\S.*)$")
# "1. Intro", "2.3 Scope", "4) Risks": a short, capitalised line that is not a sentence.
NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+[A-ZÀ-Ý].{0,80}$")


@dataclass(frozen=True)
class Block:
    kind: str  # "heading" | "table" | "text"
    text: str
    page: int | None
    level: int = 0  # headings only: 1 = top level


@dataclass
class ChunkDraft:
    """A chunk before it is saved (pure data: easy to test without a database)."""

    index: int
    text: str
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    kind: str
    token_count: int


@dataclass
class _Buffer:
    """The chunk being filled."""

    blocks: list[Block] = field(default_factory=list)
    path: list[str] = field(default_factory=list)

    def words(self) -> int:
        return sum(count_words(block.text) for block in self.blocks)


def count_words(text: str) -> int:
    return len(text.split())


def approx_tokens(text: str) -> int:
    return math.ceil(count_words(text) * TOKENS_PER_WORD)


# --- Step 1: pages -> blocks ---------------------------------------------------


def _heading_level(paragraph: str) -> tuple[int, str] | None:
    """(level, title) when the paragraph is a heading, else None."""
    if "\n" in paragraph:
        return None
    markdown = MARKDOWN_HEADING.match(paragraph)
    if markdown:
        return len(markdown.group(1)), markdown.group(2).strip()
    numbered = NUMBERED_HEADING.match(paragraph)
    if numbered and not paragraph.endswith((".", ",", ";", ":")):
        return numbered.group(1).count(".") + 1, paragraph
    return None


def _is_table(paragraph: str) -> bool:
    lines = paragraph.split("\n")
    return len(lines) >= 2 and all("|" in line for line in lines)


def _paragraphs(text: str) -> list[str]:
    """Blank-line separated paragraphs; a Markdown heading line is always its own paragraph."""
    result: list[str] = []
    current: list[str] = []

    def close() -> None:
        if current:
            result.append("\n".join(current).strip())
            current.clear()

    for line in text.split("\n"):
        if not line.strip():
            close()
        elif MARKDOWN_HEADING.match(line.strip()):
            close()
            result.append(line.strip())
        else:
            current.append(line.rstrip())
    close()
    return [paragraph for paragraph in result if paragraph]


def to_blocks(pages: list[Page]) -> list[Block]:
    blocks: list[Block] = []
    for page in pages:
        for paragraph in _paragraphs(page.text):
            heading = _heading_level(paragraph)
            if heading:
                blocks.append(Block("heading", heading[1], page.number, heading[0]))
            elif _is_table(paragraph):
                blocks.append(Block("table", paragraph, page.number))
            else:
                blocks.append(Block("text", paragraph, page.number))
    return blocks


# --- Step 2: blocks -> chunks --------------------------------------------------


def _split_long(text: str, max_words: int) -> list[str]:
    """Cut an over-long paragraph in windows of `max_words` words (naive on purpose)."""
    words = text.split()
    return [" ".join(words[start : start + max_words]) for start in range(0, len(words), max_words)]


def _split_table(text: str, max_words: int) -> list[str]:
    """Cut a big table between ROWS (never in the middle of a row)."""
    parts, current, size = [], [], 0
    for row in text.split("\n"):
        if current and size + count_words(row) > max_words:
            parts.append("\n".join(current))
            current, size = [], 0
        current.append(row)
        size += count_words(row)
    return parts + ["\n".join(current)]


def _heading_path(stack: list[tuple[int, str]], level: int, title: str) -> list[tuple[int, str]]:
    """The new heading replaces any heading of the same or deeper level."""
    kept = [(lvl, text) for lvl, text in stack if lvl < level]
    return kept + [(level, title)]


def _draft(index: int, blocks: list[Block], path: list[str], kind: str) -> ChunkDraft:
    pages = [block.page for block in blocks if block.page is not None]
    text = "\n\n".join(block.text for block in blocks)
    return ChunkDraft(
        index=index,
        text=text,
        page_start=min(pages) if pages else None,
        page_end=max(pages) if pages else None,
        heading_path=list(path),
        kind=kind,
        token_count=approx_tokens(text),
    )


def chunk_pages(pages: list[Page], target_words: int = TARGET_WORDS, max_words: int = MAX_WORDS) -> list[ChunkDraft]:
    """Cut the pages of a document into chunks (see the module docstring)."""
    drafts: list[ChunkDraft] = []
    stack: list[tuple[int, str]] = []
    buffer = _Buffer()

    def current_path() -> list[str]:
        return [title for _, title in stack]

    def flush() -> None:
        if buffer.blocks:
            drafts.append(_draft(len(drafts), buffer.blocks, buffer.path, DocumentChunk.Kind.TEXT))
        buffer.blocks, buffer.path = [], current_path()

    def emit_alone(block: Block, kind: str, pieces: list[str]) -> None:
        for piece in pieces:
            drafts.append(_draft(len(drafts), [Block(block.kind, piece, block.page)], current_path(), kind))

    for block in to_blocks(pages):
        if block.kind == "heading":
            flush()
            stack = _heading_path(stack, block.level, block.text)
            buffer.path = current_path()
        elif block.kind == "table":
            flush()
            emit_alone(block, DocumentChunk.Kind.TABLE, _split_table(block.text, max_words))
        else:
            pieces = _split_long(block.text, max_words) if count_words(block.text) > max_words else [block.text]
            for piece in pieces:
                if buffer.blocks and buffer.words() + count_words(piece) > target_words:
                    flush()
                buffer.blocks.append(Block("text", piece, block.page))
    flush()
    return drafts
