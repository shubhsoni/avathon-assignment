"""
agents.py — three agents that pass a document through in sequence:

    Reader -> Summarizer -> Approver

Each step hands the next one a message. A message is just a dict:

    {
        "id":   short unique id
        "from": who sent it
        "to":   who it's for
        "type": what kind of message this is
        "doc":  which document this is about
        "data": the actual content (shape depends on "type")
        "time": when it was sent
    }
"""

import uuid
from datetime import datetime, timezone

import tools
import llm

# Topics the Reader looks for, and the words that count as a match.
TOPIC_KEYWORDS = {
    "termination": ["terminate", "termination"],
    "penalty": ["penalty", "liquidated damages", "fine of"],
    "renewal": ["renew", "renewal", "auto-renew"],
    "confidential": ["confidential", "non-disclosure", "nda"],
    "procedure": ["procedure", "step 1", "escalate", "incident"],
}

# Everything we look for = the 5 topics above, plus dates and amounts.
ALL_FIELDS = list(TOPIC_KEYWORDS.keys()) + ["dates", "amounts"]

# Below this confidence, a human has to look before we move on.
CONFIDENCE_THRESHOLD = 0.5


def new_message(sender, recipient, kind, doc, data):
    return {
        "id": str(uuid.uuid4())[:8],
        "from": sender,
        "to": recipient,
        "type": kind,
        "doc": doc,
        "data": data,
        "time": datetime.now(timezone.utc).isoformat(),
    }


class Reader:
    """Reads the raw document and pulls out fields using the tool in
    tools.py. Doesn't judge or interpret anything — just extraction."""

    name = "reader"

    def run(self, doc, text):
        topics_found = tools.find_matching_sentences(text, TOPIC_KEYWORDS)
        dates_and_amounts = tools.find_dates_and_amounts(text)
        found = {**topics_found, **dates_and_amounts}

        matches = sum(1 for field in ALL_FIELDS if found.get(field))
        data = {"found": found, "matches": matches, "possible": len(ALL_FIELDS)}
        return new_message(self.name, "summarizer", "fields_extracted", doc, data)


class Summarizer:
    """Turns the extracted fields into a short summary, a category label,
    and a confidence score (what fraction of fields we actually found)."""

    name = "summarizer"

    def run(self, message):
        found = message["data"]["found"]
        confidence = message["data"]["matches"] / message["data"]["possible"]

        topics_with_hits = ("termination", "penalty", "renewal", "confidential", "procedure")
        highlights = [found[topic][0] for topic in topics_with_hits if found.get(topic)]
        summary = " ".join(highlights[:3]) if highlights else "No key clauses or fields detected."

        if found.get("termination") and found.get("penalty"):
            category = "high-risk contract"
        elif found.get("procedure"):
            category = "operational SOP"
        elif found.get("confidential"):
            category = "confidential/NDA document"
        else:
            category = "general document/email"

        data = {"summary": summary, "category": category, "confidence": round(confidence, 2)}
        return new_message(self.name, "approver", "summary_ready", message["doc"], data)


class Approver:
    """Gatekeeper. Approves confident results automatically. Anything below
    the threshold needs a second opinion before it can proceed — either a
    real human (mode="human") or an LLM standing in for one (mode="llm",
    the default)."""

    name = "approver"

    def run(self, message, mode="llm"):
        doc = message["doc"]
        confidence = message["data"]["confidence"]
        summary = message["data"]["summary"]
        category = message["data"]["category"]

        if confidence >= CONFIDENCE_THRESHOLD:
            decision = "approved"
            needs_review = False
            reason = None
        else:
            needs_review = True
            if mode == "human":
                print(f"\n[NEEDS HUMAN REVIEW] '{doc}' — confidence only {confidence}")
                print(f"  Summary : {summary}")
                print(f"  Category: {category}")
                answer = input("  Approve? (y/n): ").strip().lower()
                decision = "approved by human" if answer == "y" else "rejected by human"
                reason = "A human reviewed this at the checkpoint above."
            else:
                try:
                    decision, reason = llm.review_with_llm(doc, summary, category, confidence)
                except Exception as e:
                    decision = "escalated (llm unreachable)"
                    reason = f"Could not reach the LLM reviewer: {e}"

        data = {"decision": decision, "confidence": confidence, "needs_review": needs_review}
        if reason:
            data["reason"] = reason
        return new_message(self.name, "orchestrator", "review_done", doc, data)
