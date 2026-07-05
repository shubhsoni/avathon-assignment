"""
main.py — runs every document in data/docs through Reader -> Summarizer ->
Approver and saves the full conversation for each one to
traces/<doc>_trace.json.

Usage:
    python3 main.py          # low-confidence docs get a second opinion from an LLM (via Ollama)
    python3 main.py --human  # low-confidence docs pause for a real human prompt instead
"""

import argparse
import json
import os

from agents import Reader, Summarizer, Approver

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(ROOT, "data", "docs")
TRACES_DIR = os.path.join(ROOT, "traces")


def process_document(doc, text, mode):
    reader, summarizer, approver = Reader(), Summarizer(), Approver()

    step1 = reader.run(doc, text)
    step2 = summarizer.run(step1)
    step3 = approver.run(step2, mode=mode)
    return [step1, step2, step3]


def main():
    parser = argparse.ArgumentParser(description="Run the document pipeline on everything in data/docs.")
    parser.add_argument("--human", action="store_true",
                         help="Use a real human prompt instead of the LLM reviewer for low-confidence docs.")
    args = parser.parse_args()
    mode = "human" if args.human else "llm"

    os.makedirs(TRACES_DIR, exist_ok=True)
    filenames = sorted(f for f in os.listdir(DOCS_DIR) if f.endswith(".txt"))
    print(f"Found {len(filenames)} document(s) — checkpoint mode: {mode}\n")

    decision_counts = {}
    for filename in filenames:
        doc = filename[:-4]
        with open(os.path.join(DOCS_DIR, filename), encoding="utf-8") as f:
            text = f.read()

        messages = process_document(doc, text, mode)

        with open(os.path.join(TRACES_DIR, f"{doc}_trace.json"), "w", encoding="utf-8") as f:
            json.dump(messages, f, indent=2)

        category = messages[1]["data"]["category"]
        result = messages[2]["data"]
        decision_counts[result["decision"]] = decision_counts.get(result["decision"], 0) + 1
        print(f"  {doc:30s} category={category:28s} confidence={result['confidence']:<5} decision={result['decision']}")

    print("\nTraces saved to traces/")
    print("Summary:", ", ".join(f"{count} {decision}" for decision, count in decision_counts.items()))


if __name__ == "__main__":
    main()
