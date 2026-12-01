import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.config import DOCS_DIR
from src.document_loader import DocumentLoader
from src.vector_store import VectorStore


def main():
    print("=" * 60)
    print(" NEXUSCORE CORPORATE KNOWLEDGE BASE - DOCUMENT INDEXER")
    print("=" * 60)
    print(f"Reading markdown documents from: {DOCS_DIR}")

    loader = DocumentLoader(docs_dir=DOCS_DIR)
    chunks = loader.load_documents()
    print(f"Successfully parsed {len(chunks)} contextual chunks across documents.")

    vector_store = VectorStore()
    total_indexed = vector_store.index_chunks(chunks)

    print("-" * 60)
    print(f"✅ Indexing Complete! Total chunks stored in ChromaDB: {total_indexed}")
    print(f"ChromaDB Collection count: {vector_store.count()}")
    print("=" * 60)


if __name__ == "__main__":
    main()
