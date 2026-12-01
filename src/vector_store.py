from pathlib import Path
from typing import List, Dict, Any, Optional
import chromadb
from sentence_transformers import SentenceTransformer
from src.config import CHROMA_DB_DIR, CHROMA_COLLECTION_NAME, EMBEDDING_MODEL_NAME
from src.document_loader import DocumentChunk


class VectorStore:
    """ChromaDB Vector Store powered by Hugging Face Sentence-Transformers."""

    def __init__(self, persist_dir: Path = CHROMA_DB_DIR, model_name: str = EMBEDDING_MODEL_NAME):
        self.persist_dir = persist_dir
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize Hugging Face embedding model locally
        print(f"Loading Hugging Face embedding model '{model_name}'...")
        try:
            self.embedder = SentenceTransformer(model_name, local_files_only=True)
        except Exception:
            self.embedder = SentenceTransformer(model_name)
        
        # Initialize Persistent ChromaDB Client
        self.client = chromadb.PersistentClient(path=str(self.persist_dir))
        self.collection = self.client.get_or_create_collection(
            name=CHROMA_COLLECTION_NAME,
            metadata={"description": "NexusCore Corporate Knowledge Base"}
        )

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Encodes texts into vector embeddings."""
        embeddings = self.embedder.encode(texts, show_progress_bar=False, normalize_embeddings=True)
        return embeddings.tolist()

    def index_chunks(self, chunks: List[DocumentChunk], batch_size: int = 50) -> int:
        """Indexes document chunks into ChromaDB."""
        if not chunks:
            return 0

        total = len(chunks)
        print(f"Indexing {total} chunks into ChromaDB collection '{CHROMA_COLLECTION_NAME}'...")

        for i in range(0, total, batch_size):
            batch = chunks[i : i + batch_size]
            ids = [c.chunk_id for c in batch]
            documents = [c.content for c in batch]
            metadatas = [c.metadata for c in batch]
            embeddings = self.embed_texts(documents)

            self.collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings
            )
            print(f"  Indexed batch {i + 1} to {min(i + batch_size, total)} / {total}")

        return total

    def query(
        self,
        query_text: str,
        top_k: int = 4,
        where_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Queries the vector store for semantic matches."""
        query_embedding = self.embed_texts([query_text])[0]
        
        kwargs: Dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": top_k,
            "include": ["documents", "metadatas", "distances"]
        }
        if where_filter:
            kwargs["where"] = where_filter

        results = self.collection.query(**kwargs)
        
        formatted_results = []
        if results and results["documents"]:
            docs = results["documents"][0]
            metas = results["metadatas"][0] if results["metadatas"] else [{}] * len(docs)
            distances = results["distances"][0] if results["distances"] else [0.0] * len(docs)
            ids = results["ids"][0] if results["ids"] else [""] * len(docs)

            for doc_id, doc, meta, dist in zip(ids, docs, metas, distances):
                formatted_results.append({
                    "id": doc_id,
                    "content": doc,
                    "metadata": meta,
                    "distance": dist,
                    "similarity_score": round(1.0 - (dist if dist <= 1.0 else dist / 2.0), 4)
                })

        return formatted_results

    def count(self) -> int:
        return self.collection.count()
