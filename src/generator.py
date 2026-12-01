import os
from typing import List, Dict, Any, Optional
from src.config import GEMINI_API_KEY, GEMINI_MODEL


class GeminiGenerator:
    """Answers user queries grounded in retrieved document context using Gemini API."""

    def __init__(self, api_key: Optional[str] = None, model: str = GEMINI_MODEL):
        self.api_key = api_key or GEMINI_API_KEY
        self.model = model
        self.client = None

        if self.api_key and self.api_key != "your_gemini_api_key_here":
            try:
                from google import genai
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"[Warning] Failed to initialize google-genai client: {e}")
        else:
            print("[Info] No active GEMINI_API_KEY detected in .env. Generator running in fallback mode.")

    def generate_response(
        self,
        query: str,
        retrieved_contexts: List[Dict[str, Any]],
        system_instruction: Optional[str] = None
    ) -> Dict[str, Any]:
        """Generates a grounded response from retrieved contexts."""
        if not retrieved_contexts:
            return {
                "answer": "I could not find any relevant documents in the knowledge base to answer your question.",
                "model": self.model,
                "used_fallback": False,
                "sources": []
            }

        # Build context prompt
        context_blocks = []
        sources = []
        for idx, item in enumerate(retrieved_contexts, 1):
            source_file = item.get("metadata", {}).get("filename", f"Doc {idx}")
            sources.append(source_file)
            classification = item.get("metadata", {}).get("classification", "Unknown")
            context_blocks.append(
                f"--- Document Source {idx}: {source_file} (Classification: {classification}) ---\n"
                f"{item['content']}"
            )

        formatted_context = "\n\n".join(context_blocks)
        
        prompt = (
            f"You are the internal AI Knowledge Assistant for NexusCore Technologies.\n"
            f"Answer the user's question accurately and concisely based ONLY on the provided document excerpts below.\n"
            f"If the answer cannot be found in the excerpts, state clearly that the information is not available.\n\n"
            f"=== RETRIEVED CORPORATE DOCUMENTS ===\n"
            f"{formatted_context}\n\n"
            f"=== USER QUESTION ===\n"
            f"{query}\n\n"
            f"=== YOUR ANSWER ==="
        )

        if self.client:
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=prompt
                )
                answer_text = response.text if response.text else "No response generated."
                return {
                    "answer": answer_text,
                    "model": self.model,
                    "used_fallback": False,
                    "sources": list(set(sources))
                }
            except Exception as e:
                return {
                    "answer": f"[Error calling Gemini API: {e}]",
                    "model": self.model,
                    "used_fallback": True,
                    "sources": list(set(sources))
                }
        else:
            # Fallback simulator when API key is not yet set
            fallback_answer = (
                f"[GEMINI API KEY NOT CONFIGURED]\n\n"
                f"Retrieved {len(retrieved_contexts)} relevant document chunk(s):\n"
            )
            for idx, item in enumerate(retrieved_contexts, 1):
                meta = item.get("metadata", {})
                fallback_answer += (
                    f"\n[{idx}] File: {meta.get('filename')} (Classification: {meta.get('classification')})\n"
                    f"Snippet: {item['content'][:250]}...\n"
                )
            fallback_answer += (
                f"\nTo enable live generative responses with Gemini {self.model}:\n"
                f"1. Add your key to .env: GEMINI_API_KEY=AIzaSy...\n"
                f"2. Re-run your query!"
            )
            return {
                "answer": fallback_answer,
                "model": "local-fallback",
                "used_fallback": True,
                "sources": list(set(sources))
            }
