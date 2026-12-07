"""The chunker is pure data in, data out: no database needed."""
from apps.documents.chunking import chunk_pages, count_words
from apps.documents.extraction import Page


def words(n: int, word: str = "lorem") -> str:
    return " ".join([word] * n)


def test_short_text_is_a_single_chunk():
    chunks = chunk_pages([Page(None, "One paragraph.\n\nAnother one.")])
    assert len(chunks) == 1
    assert chunks[0].index == 0 and chunks[0].kind == "TEXT" and chunks[0].page_start is None


def test_paragraphs_are_packed_until_the_target_size():
    text = "\n\n".join(words(60) for _ in range(6))  # 360 words
    chunks = chunk_pages([Page(None, text)], target_words=150, max_words=200)
    assert len(chunks) > 1
    assert all(count_words(c.text) <= 200 for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_a_huge_paragraph_is_cut_in_windows():
    chunks = chunk_pages([Page(None, words(500))], target_words=100, max_words=120)
    assert len(chunks) >= 4 and all(count_words(c.text) <= 120 for c in chunks)


def test_headings_start_a_new_chunk_and_build_the_path():
    text = "# Guide\n\nIntro text.\n\n## Install\n\nRun the installer.\n\n## Use\n\nOpen the app.\n\n# Appendix\n\nExtra."
    chunks = chunk_pages([Page(None, text)])
    assert [c.heading_path for c in chunks] == [["Guide"], ["Guide", "Install"], ["Guide", "Use"], ["Appendix"]]
    assert "Run the installer." in chunks[1].text


def test_numbered_headings_are_recognised_but_sentences_are_not():
    text = "1. Introduction\n\nBody of the intro.\n\n1.1 Scope\n\nBody of the scope.\n\n2. This is a sentence.\n\nText."
    chunks = chunk_pages([Page(None, text)])
    assert chunks[0].heading_path == ["1. Introduction"]
    assert chunks[1].heading_path == ["1. Introduction", "1.1 Scope"]
    # A line ending with a full stop is body text, not a heading.
    assert "2. This is a sentence." in chunks[1].text


def test_page_numbers_follow_the_text():
    pages = [Page(1, words(60)), Page(2, words(60)), Page(3, words(60))]
    chunks = chunk_pages(pages, target_words=150, max_words=200)
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 3
    assert all(c.page_end >= c.page_start for c in chunks)
    # A chunk that packs two pages spans both: this is what the citation prints.
    assert any(c.page_start != c.page_end for c in chunks)


def test_tables_get_their_own_chunk():
    table = "| name | qty |\n| apple | 3 |\n| pear | 5 |"
    chunks = chunk_pages([Page(None, f"Before.\n\n{table}\n\nAfter.")])
    assert [c.kind for c in chunks] == ["TEXT", "TABLE", "TEXT"]
    assert "| pear | 5 |" in chunks[1].text


def test_empty_text_gives_no_chunk_and_tokens_are_approximated():
    assert chunk_pages([Page(None, ""), Page(2, "  \n\n ")]) == []
    chunk = chunk_pages([Page(None, words(100))])[0]
    assert chunk.token_count == 130
