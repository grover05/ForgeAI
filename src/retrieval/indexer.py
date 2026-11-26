from collections import Counter
import csv
import io
import math
import os
import re
from typing import Any, Dict, List, Optional
from pypdf import PdfReader

from src.models import ChunkingConfig, DocumentChunk, RetrievalConfig, RetrievedPassage

# Lightweight, zero-dependency English stop words
_STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "aren't", "as", "at", "be", "because", "been", "before", "being", "below", "between", "both",
    "but", "by", "can", "can't", "cannot", "could", "couldn't", "did", "didn't", "do", "does",
    "doesn't", "doing", "don't", "down", "during", "each", "few", "for", "from", "further", "had",
    "hadn't", "has", "hasn't", "have", "haven't", "having", "he", "he'd", "he'll", "he's", "her",
    "here", "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i", "i'd",
    "i'll", "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself",
    "let's", "me", "more", "most", "mustn't", "my", "myself", "no", "nor", "not", "of", "off",
    "on", "once", "only", "or", "other", "ought", "our", "ours", "ourselves", "out", "over", "own",
    "same", "shan't", "she", "she'd", "she'll", "she's", "should", "shouldn't", "so", "some",
    "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves", "then",
    "there", "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this",
    "those", "through", "to", "too", "under", "until", "up", "very", "was", "wasn't", "we",
    "we'd", "we'll", "we're", "we've", "were", "weren't", "what", "what's", "when", "when's",
    "where", "where's", "which", "while", "who", "who's", "whom", "why", "why's", "with",
    "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're", "you've", "your", "yours"
}


def _tokenize(text: str) -> List[str]:
    tokens = re.findall(r"\b[a-zA-Z0-9_\-#]+\b", text.lower())
    return [t for t in tokens if t not in _STOP_WORDS and len(t) > 1]


class BM25Retriever:
    """
    Lightweight, thread-safe BM25 vector indexer implemented in pure Python.
    Avoids native OpenMP thread deadlocks and executes in < 1ms.
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.doc_len: List[int] = []
        self.avg_doc_len: float = 0.0
        self.doc_freqs: Dict[str, int] = {}
        self.term_freqs: List[Counter] = []
        self.idf: Dict[str, float] = {}
        self.num_docs: int = 0

    def fit(self, corpus: List[str]):
        self.num_docs = len(corpus)
        if self.num_docs == 0:
            return

        self.doc_len = []
        self.term_freqs = []
        df_counts: Counter = Counter()

        for doc in corpus:
            tokens = _tokenize(doc)
            self.doc_len.append(len(tokens))
            counts = Counter(tokens)
            self.term_freqs.append(counts)
            for term in counts.keys():
                df_counts[term] += 1

        self.avg_doc_len = sum(self.doc_len) / max(self.num_docs, 1)

        # Calculate BM25 IDF with smoothing
        self.idf = {}
        for term, df in df_counts.items():
            # BM25 standard Robertson IDF
            self.idf[term] = math.log((self.num_docs - df + 0.5) / (df + 0.5) + 1.0)

    def score(self, query: str) -> List[float]:
        if self.num_docs == 0:
            return []

        q_tokens = _tokenize(query)
        scores = [0.0] * self.num_docs

        for token in q_tokens:
            if token not in self.idf:
                continue
            idf_val = self.idf[token]
            for doc_idx, tf_counter in enumerate(self.term_freqs):
                freq = tf_counter.get(token, 0)
                if freq == 0:
                    continue
                d_len = self.doc_len[doc_idx]
                numerator = freq * (self.k1 + 1.0)
                denominator = freq + self.k1 * (1.0 - self.b + self.b * (d_len / max(self.avg_doc_len, 1.0)))
                scores[doc_idx] += idf_val * (numerator / denominator)

        # Normalize scores to [0.0, 1.0]
        max_s = max(scores) if scores else 0.0
        if max_s > 0.0:
            scores = [round(s / max_s, 4) for s in scores]
        return scores


class DocumentIndexer:
    """
    Generic ingestion, chunking, and retrieval pipeline supporting PDF, TXT, MD, and CSV.
    Preserves fine-grained source metadata for strict grounding verification.
    """

    def __init__(
        self,
        chunking_config: Optional[ChunkingConfig] = None,
        retrieval_config: Optional[RetrievalConfig] = None,
    ):
        self.chunking_config = chunking_config or ChunkingConfig()
        self.retrieval_config = retrieval_config or RetrievalConfig()
        self.raw_documents: Dict[str, str] = {}
        self.raw_csvs: Dict[str, str] = {}
        self.chunks: List[DocumentChunk] = []
        self.bm25_index: Optional[BM25Retriever] = None

    def ingest_file(self, file_path: str, content_bytes: Optional[bytes] = None) -> str:
        filename = os.path.basename(file_path)
        ext = os.path.splitext(filename)[1].lower()

        if content_bytes is not None:
            raw_bytes = content_bytes
        else:
            with open(file_path, "rb") as f:
                raw_bytes = f.read()

        text = ""
        if ext == ".pdf":
            try:
                reader = PdfReader(io.BytesIO(raw_bytes))
                pages = []
                for idx, page in enumerate(reader.pages):
                    page_text = page.extract_text() or ""
                    pages.append(f"[Page {idx+1}]\n{page_text}")
                text = "\n\n".join(pages)
            except Exception as e:
                text = f"[Error reading PDF {filename}: {str(e)}]"
        elif ext == ".csv":
            try:
                decoded = raw_bytes.decode("utf-8", errors="replace")
                self.raw_csvs[filename] = decoded
                reader = csv.reader(io.StringIO(decoded))
                rows = list(reader)
                if rows:
                    header = rows[0]
                    formatted_rows = []
                    for r_idx, row in enumerate(rows[1:], start=1):
                        row_desc = ", ".join(f"{h}: {val}" for h, val in zip(header, row))
                        formatted_rows.append(f"[Row {r_idx}] {row_desc}")
                    text = "\n".join(formatted_rows)
                else:
                    text = ""
            except Exception as e:
                text = f"[Error reading CSV {filename}: {str(e)}]"
        else:
            text = raw_bytes.decode("utf-8", errors="replace")

        self.raw_documents[filename] = text
        return text

    def ingest_directory(self, dir_path: str) -> List[str]:
        ingested = []
        if not os.path.exists(dir_path):
            return ingested
        for fname in sorted(os.listdir(dir_path)):
            full_path = os.path.join(dir_path, fname)
            if os.path.isfile(full_path):
                self.ingest_file(full_path)
                ingested.append(fname)
        self.build_index()
        return ingested

    def build_index(self):
        self.chunks.clear()
        chunk_size = self.chunking_config.chunk_size
        overlap = self.chunking_config.chunk_overlap

        for doc_name, text in self.raw_documents.items():
            if not text.strip():
                continue

            start = 0
            chunk_id = 0
            text_len = len(text)

            while start < text_len:
                end = min(start + chunk_size, text_len)
                if end < text_len:
                    break_point = max(text.rfind("\n", start, end), text.rfind(". ", start, end))
                    if break_point > start + (chunk_size // 2):
                        end = break_point + 1

                chunk_text = text[start:end].strip()
                if chunk_text:
                    self.chunks.append(
                        DocumentChunk(
                            doc_name=doc_name,
                            chunk_id=chunk_id,
                            text=chunk_text,
                            metadata={"start_char": start, "end_char": end}
                        )
                    )
                    chunk_id += 1

                if end >= text_len:
                    break
                start = max(start + 1, end - overlap)

        if not self.chunks:
            self.bm25_index = None
            return

        corpus = [c.text for c in self.chunks]
        self.bm25_index = BM25Retriever()
        self.bm25_index.fit(corpus)

    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[RetrievedPassage]:
        if not self.chunks or self.bm25_index is None:
            return []

        k = top_k or self.retrieval_config.top_k
        scores = self.bm25_index.score(query)

        # Sort indices by score descending
        sorted_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        results: List[RetrievedPassage] = []

        for idx in sorted_indices:
            score = scores[idx]
            chunk = self.chunks[idx]
            results.append(
                RetrievedPassage(
                    doc_name=chunk.doc_name,
                    chunk_id=chunk.chunk_id,
                    text=chunk.text,
                    score=score,
                    metadata=chunk.metadata
                )
            )

        return results

    def get_document_names(self) -> List[str]:
        return list(self.raw_documents.keys())

    def get_csv_content(self, filename: Optional[str] = None) -> Optional[str]:
        if filename and filename in self.raw_csvs:
            return self.raw_csvs[filename]
        if self.raw_csvs:
            return next(iter(self.raw_csvs.values()))
        return None
