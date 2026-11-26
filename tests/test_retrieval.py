import pytest
from src.models import ChunkingConfig, RetrievalConfig
from src.retrieval.indexer import DocumentIndexer


def test_document_ingestion_and_chunking():
    indexer = DocumentIndexer(
        chunking_config=ChunkingConfig(chunk_size=120, chunk_overlap=30)
    )
    sample_text = (
        "Section 1: General Guidelines.\n"
        "All engineers must complete documentation before releasing new microservices.\n\n"
        "Section 2: Testing Policies.\n"
        "Unit test coverage must exceed 80 percent across all production packages.\n\n"
        "Section 3: Deployment Verification.\n"
        "Canary deployments must run for at least 15 minutes before global rollout."
    )
    indexer.raw_documents["guide.txt"] = sample_text
    indexer.build_index()

    assert len(indexer.chunks) > 1
    assert all(c.doc_name == "guide.txt" for c in indexer.chunks)


def test_bm25_retrieval():
    indexer = DocumentIndexer(retrieval_config=RetrievalConfig(top_k=2))
    indexer.raw_documents["alpha.txt"] = "The cryogenic pump requires liquid nitrogen cooling."
    indexer.raw_documents["beta.txt"] = "The solar panel array generates 500 kilowatts at peak sunlight."
    indexer.build_index()

    results = indexer.retrieve("liquid nitrogen cooling pump")
    assert len(results) >= 1
    assert results[0].doc_name == "alpha.txt"
    assert results[0].score > 0.0


def test_csv_ingestion():
    indexer = DocumentIndexer()
    csv_bytes = b"sku,title,cost\nA1,Relay,15\nB2,Switch,30\n"
    indexer.ingest_file("parts.csv", content_bytes=csv_bytes)
    assert "parts.csv" in indexer.raw_csvs
    assert "sku: A1" in indexer.raw_documents["parts.csv"]
