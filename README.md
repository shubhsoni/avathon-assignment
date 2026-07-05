# Track A (Agentic AI) · Scenario S2 (Gen AI for Enterprise Documents)

Minimal 3-agent pipeline that ingests unstructured enterprise documents
(contracts, SOPs, emails, reports), extracts key fields, classifies/summarizes
them, and routes low-confidence cases to a human reviewer.

## Problem

A company has a pile of unstructured documents (contracts, SOPs, emails,
reports). We want agents that extract key fields, classify the document, and
flag anything the system isn't confident about — instead of a single LLM call
guessing on everything with no visibility into *why*.

## Agents & roles

| Agent | Role | Uses a tool? |
|---|---|---|
| `Reader` | Pulls structured signal (clauses, dates, amounts) out of raw text | Yes — calls `tools.find_matching_sentences` / `tools.find_dates_and_amounts` (a simple retrieval tool) |
| `Summarizer` | Turns the extracted fields into a summary, a category label, and a confidence score (field coverage) | No |
| `Approver` | Gatekeeper: approves confident results automatically, sends the rest to a second opinion (LLM by default, or a real human with `--human`) | Yes — calls `llm.review_with_llm` (Ollama) unless `--human` is passed |

Pipeline: `Reader -> Summarizer -> Approver`. Each step only sees the message
handed to it by the previous step — no shared global state.

## Message schema

Every message between agents is a plain dict:

```json
{
  "id": "3f9a1c2b",
  "from": "reader",
  "to": "summarizer",
  "type": "fields_extracted",
  "doc": "contract_acme_supply",
  "data": { "found": {"...": "..."}, "matches": 6, "possible": 7 },
  "time": "2026-07-05T12:00:00+00:00"
}
```

`type` values used: `fields_extracted`, `summary_ready`, `review_done`.

## Review checkpoint (LLM-in-the-loop, human optional)

`Approver` approves automatically when confidence ≥ 0.5. Below that, it needs
a second opinion before proceeding:

- `python3 src/main.py` (default) → sends the doc, its summary, category, and confidence to an LLM via Ollama (`src/llm.py`), which replies `APPROVE`/`REJECT` plus a one-line reason. If Ollama isn't reachable, the decision is logged as `escalated (llm unreachable)` instead of crashing the run.
- `python3 src/main.py --human` → real checkpoint instead: pauses on `input()` and asks you to approve/reject.

Note for the write-up: the original Track A spec calls for a *human*
checkpoint. Defaulting to an LLM reviewer is faster to demo end-to-end, but
it's an LLM approving its own kind of decision, not a person — worth naming
as a deliberate trade-off, with `--human` kept as the literal human-in-the-
loop path.

## Run it

```bash
cd track-a-s2
pip install -r requirements.txt
python3 src/main.py            # LLM reviews low-confidence docs
python3 src/main.py --human    # you review them instead
```

`Reader` and `Summarizer` use only the Python standard library. `Approver`
needs the `ollama` package and a reachable Ollama instance only when using
the default (LLM) mode — `--human` mode has no extra dependencies.

## Output

One trace file per document in `traces/<doc>_trace.json` — the full 3-message
conversation for that document. Across the 6 sample docs:

- **Success path**: `contract_acme_supply`, `contract_beta_services` — clear contracts with termination + penalty + renewal + confidential clauses → high field coverage → `approved`.
- **Edge case / failure path**: `sop_incident_response`, `email_vendor_delay`, `contract_gamma_partial`, `report_quarterly_review` — legitimate documents that just don't match the contract-shaped keyword topics (an SOP, an informal email, a redacted excerpt, a business report) → low coverage → sent to the review checkpoint (`approved by LLM` / `rejected by LLM` / `escalated (llm unreachable)`) instead of being silently mis-filed.

That last group is the interesting failure mode worth discussing in the
write-up: the confidence heuristic is calibrated for contracts, so
non-contract documents look "low confidence" even when extraction is working
correctly. That's a silent-failure risk (documents no one has flagged simply
because they don't have this exact shape) — mitigated here by defaulting to
escalation instead of a guess whenever coverage is low. A better long-term fix
would be a document-type-aware coverage baseline.

## Data

All 6 documents in `data/docs/` are hand-written synthetic examples (no real
company data). They're intentionally short and varied in structure to
exercise both the approval and escalation paths.
