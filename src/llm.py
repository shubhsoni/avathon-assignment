"""
llm.py — instead of pausing for a human, the low-confidence checkpoint can
ask an LLM (via Ollama) for a second opinion: approve or reject, plus a
short reasoning note. Same checkpoint idea as human-in-the-loop, just with
a model doing the reviewing.
"""

import os

try:
    import ollama
except ImportError:
    ollama = None

DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "gemma4:cloud")


def chat(prompt: str, model: str = DEFAULT_MODEL) -> str:
    """Send a prompt to Ollama and return the assistant's reply content."""
    if ollama is None:
        raise RuntimeError("The 'ollama' package is not installed. Run: pip install ollama")
    response = ollama.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.get("message", {}).get("content", "")


def review_with_llm(doc, summary, category, confidence):
    """Ask the LLM to approve or reject a low-confidence classification.

    Returns (decision, reasoning) — decision is "approved by LLM" or
    "rejected by LLM"; reasoning is the model's own explanation, used as-is.
    """
    prompt = (
        "You are the review checkpoint for a document classification pipeline. "
        "The automated classifier was not confident, so it needs a second "
        "opinion before proceeding.\n\n"
        f"Document: {doc}\n"
        f"Proposed category: {category}\n"
        f"Confidence score: {confidence} (0-1 scale, higher = more confident)\n"
        f"Extracted summary: {summary}\n\n"
        "Reply in exactly this format:\n"
        "Decision: APPROVE or REJECT\n"
        "Reason: <one or two sentences explaining why>"
    )
    reply = chat(prompt).strip()

    # Simple heuristic: whichever keyword shows up first is the decision.
    lower = reply.lower()
    approve_at = lower.find("approve")
    reject_at = lower.find("reject")
    if reject_at != -1 and (approve_at == -1 or reject_at < approve_at):
        decision = "rejected by LLM"
    else:
        decision = "approved by LLM"

    return decision, reply
