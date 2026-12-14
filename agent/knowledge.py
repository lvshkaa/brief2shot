"""Small RAG layer: load markdown notes, cut them into chunks, search with BM25.

No embedding API or vector DB is needed, so it runs offline and for free.
BM25 is a classic keyword ranking formula (the same idea search engines used
before embeddings). It is easy to swap for embeddings later: only search() changes.
"""

import math
import re
from pathlib import Path

WORD_RE = re.compile(r"[a-zа-яё0-9]+", re.IGNORECASE)

# Very common words that do not help the search.
STOP_WORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "it", "this", "that", "be", "as", "at", "by", "from", "your", "you",
}


def tokenize(text: str) -> list[str]:
    words = [w.lower() for w in WORD_RE.findall(text)]
    return [w for w in words if w not in STOP_WORDS]


def split_into_chunks(text: str, source: str, max_chars: int = 700) -> list[dict]:
    """Cuts a markdown file into chunks. Each chunk remembers its nearest heading."""
    chunks = []
    heading = ""
    buffer = []

    def flush():
        if buffer:
            chunks.append({
                "source": source,
                "heading": heading,
                "text": "\n\n".join(buffer).strip(),
            })
            buffer.clear()

    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if paragraph.startswith("#"):
            # new section -> close the previous chunk
            flush()
            first_line = paragraph.splitlines()[0]
            heading = first_line.lstrip("#").strip()
            rest = paragraph[len(first_line):].strip()
            if rest:
                buffer.append(rest)
            continue
        if sum(len(p) for p in buffer) + len(paragraph) > max_chars:
            flush()
        buffer.append(paragraph)

    flush()
    return chunks


class KnowledgeBase:
    def __init__(self, folder: Path):
        self.chunks = []
        for path in sorted(Path(folder).glob("*.md")):
            text = path.read_text(encoding="utf-8")
            self.chunks.extend(split_into_chunks(text, path.name))

        # Precompute what BM25 needs: tokens of every chunk, document frequency, average length.
        self.chunk_tokens = [tokenize(c["heading"] + " " + c["text"]) for c in self.chunks]
        self.doc_freq = {}
        for tokens in self.chunk_tokens:
            for word in set(tokens):
                self.doc_freq[word] = self.doc_freq.get(word, 0) + 1
        total_len = sum(len(t) for t in self.chunk_tokens)
        self.avg_len = total_len / len(self.chunk_tokens) if self.chunk_tokens else 0

    def _bm25(self, query_words: list[str], tokens: list[str], k1=1.5, b=0.75) -> float:
        n = len(self.chunk_tokens)
        score = 0.0
        for word in query_words:
            tf = tokens.count(word)
            if tf == 0:
                continue
            df = self.doc_freq.get(word, 0)
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            norm = tf + k1 * (1 - b + b * len(tokens) / self.avg_len)
            score += idf * tf * (k1 + 1) / norm
        return score

    def search(self, query: str, top_k: int = 3) -> list[dict]:
        query_words = tokenize(query)
        if not query_words:
            return []
        results = []
        for chunk, tokens in zip(self.chunks, self.chunk_tokens):
            score = self._bm25(query_words, tokens)
            if score > 0:
                results.append({**chunk, "score": round(score, 3)})
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:top_k]
