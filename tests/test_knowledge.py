from agent.knowledge import KnowledgeBase, split_into_chunks, tokenize
from agent.tools import ROOT


def test_tokenize_drops_stop_words_and_case():
    assert tokenize("The Hook and THE close-up") == ["hook", "close", "up"]


def test_chunks_keep_heading():
    text = "# Title\n\nintro\n\n## Hooks\n\nfirst two seconds\n\nmore text"
    chunks = split_into_chunks(text, "x.md")
    assert chunks[0]["heading"] == "Title"
    assert chunks[1]["heading"] == "Hooks"
    assert "first two seconds" in chunks[1]["text"]


def test_long_section_is_split():
    text = "# A\n\n" + "\n\n".join(["word " * 50] * 5)
    chunks = split_into_chunks(text, "x.md", max_chars=300)
    assert len(chunks) > 1
    assert all(c["heading"] == "A" for c in chunks)


def test_search_finds_relevant_section():
    kb = KnowledgeBase(ROOT / "references")
    results = kb.search("how to write a hook for the first seconds", top_k=3)
    assert results
    assert results[0]["source"] == "ad_structures.md"
    assert "hook" in results[0]["heading"].lower()


def test_search_prompt_writing():
    kb = KnowledgeBase(ROOT / "references")
    results = kb.search("video model prompt consistency character", top_k=2)
    assert results[0]["source"] == "video_prompt_writing.md"


def test_search_nothing_found():
    kb = KnowledgeBase(ROOT / "references")
    assert kb.search("zzzqqq") == []
    assert kb.search("") == []
