import sys
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.rag_pipeline import RAGPipeline


def display_result(result):
    print("\n" + "=" * 70)
    print(f"❓ QUESTION: {result['query']}")
    print("=" * 70)
    print(f"\n💡 ANSWER ({result['model']}):")
    print(result["answer"])
    print("\n📚 SOURCES REFERENCED:")
    for src in result["sources"]:
        print(f" - {src}")

    print("\n🔍 RETRIEVED CHUNKS:")
    for idx, c in enumerate(result["retrieved_chunks"], 1):
        meta = c["metadata"]
        print(f" [{idx}] {meta.get('filename')} | Sim: {c.get('similarity_score')} | Class: {meta.get('classification')}")
    print("=" * 70 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Query the v1 Baseline RAG system.")
    parser.add_argument("query", nargs="?", type=str, help="Question to ask the RAG system")
    parser.add_argument("--top-k", type=int, default=4, help="Number of chunks to retrieve (default: 4)")
    args = parser.parse_args()

    pipeline = RAGPipeline()

    if args.query:
        result = pipeline.query(args.query, top_k=args.top_k)
        display_result(result)
    else:
        print("=" * 70)
        print(" NexusCore Corporate RAG (v1 Baseline)")
        print(" Type your questions below. Type 'exit' or 'quit' to quit.")
        print("=" * 70)
        while True:
            try:
                user_q = input("\nEnter query: ").strip()
                if not user_q:
                    continue
                if user_q.lower() in ["exit", "quit", "q"]:
                    break
                result = pipeline.query(user_q, top_k=args.top_k)
                display_result(result)
            except (KeyboardInterrupt, EOFError):
                print("\nExiting.")
                break


if __name__ == "__main__":
    main()
