from typing import List, Dict, Any, Optional
from src.vector_store import VectorStore
from src.generator import GeminiGenerator
from src.config import CHROMA_DB_DIR, EMBEDDING_MODEL_NAME, GEMINI_MODEL


class RAGPipeline:
    """End-to-End Baseline RAG Pipeline (v1)."""

    def __init__(
        self,
        vector_store: Optional[VectorStore] = None,
        generator: Optional[GeminiGenerator] = None
    ):
        self.vector_store = vector_store or VectorStore()
        self.generator = generator or GeminiGenerator()

    def query(
        self,
        question: str,
        top_k: int = 4,
        where_filter: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Runs baseline retrieval and generation."""
        # 1. Retrieve top-k semantic matches
        retrieved_contexts = self.vector_store.query(
            query_text=question,
            top_k=top_k,
            where_filter=where_filter
        )

        # 2. Generate response via Gemini
        generation_result = self.generator.generate_response(
            query=question,
            retrieved_contexts=retrieved_contexts
        )

        return {
            "query": question,
            "answer": generation_result["answer"],
            "model": generation_result["model"],
            "used_fallback": generation_result.get("used_fallback", False),
            "sources": generation_result.get("sources", []),
            "retrieved_chunks": retrieved_contexts
        }
