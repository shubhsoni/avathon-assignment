---
title: Technical Write-Up — Track A, Scenario S2
author: Shubham
---

# Technical Write-Up

**Name:** Shubham
**Track:** A — Agentic / Multi-Agent AI
**Scenario:** S2 — Gen AI for Enterprise Documents

---

## Section 1 — Problem & Domain

**Problem picked:** a company has a pile of unstructured documents — contracts,
SOPs, emails, reports. Someone needs to pull out the key facts (dates,
amounts, clauses), tag each document with a category, and flag the ones the
system isn't sure about, instead of silently guessing.

**Why it's a meaningful AI opportunity:** this is the classic "inbox of
documents nobody has time to read" problem. The cost of a wrong guess isn't
symmetric — approving a mis-read contract is worse than asking a human to
double-check one. That asymmetry is exactly what makes it worth building a
*pipeline with a checkpoint*, not just a classifier.

**Why Track A (agentic) is the right approach here:**

- The task naturally splits into three distinct jobs — *extract*, *interpret*,
  *gatekeep* — with different tools and different failure modes. That's a
  multi-agent decomposition, not a single-prompt task.
- The scenario explicitly asks for a human-in-the-loop checkpoint. That's an
  agentic-system concept (a decision point in a pipeline), not something a
  single ML classifier or one long LLM prompt naturally expresses.
- A single LLM call given "here's the doc, tell me everything" would hide
  *why* it decided what it decided. Splitting into agents with a message
  trail means every decision is inspectable after the fact.

---

## Section 2 — Approach & Algorithm Decisions

*(This is the section the rubric weighs most — one alternative considered
and rejected per major choice.)*

### 2.0 Why three agents, not two or four

**Chosen:** `Reader` (extract) → `Summarizer` (interpret) → `Approver`
(gatekeep) — one agent per verb.

**Alternative considered:** collapse extraction + summarization into one
agent (2 agents total), or split the Approver into a separate
"risk-scorer" + "reviewer" pair (4 agents total).

**Why rejected:** merging Reader+Summarizer would blur "what did we find"
(a fact) with "what do we think it means" (a judgment) into one step,
making it harder to tell whether a bad outcome came from missed extraction
or bad interpretation. Splitting Approver in two adds a hand-off with no
new capability — the risk score and the decision are the same piece of
reasoning today. Three agents is the smallest split where each agent has a
single, independently-testable responsibility and its own place in the
trace.

### 2.1 Custom orchestrator, not a framework

**Chosen:** three plain Python classes (`Reader`, `Summarizer`, `Approver`)
calling each other in `main.py`, passing dict messages.

**Alternative considered:** LangGraph / CrewAI / AutoGen.

**Why rejected:** for a 3-agent *linear* pipeline, a framework buys graph
visualization and built-in retries at the cost of a layer you can't fully see
into — you'd be debugging the framework's state machine, not your logic.
Think of it like using a factory assembly line's control software to run a
three-station lemonade stand: the software isn't wrong, it's just more
machine than the job needs. A plain function chain keeps every hand-off a
readable dict you can `print()` or diff — which matters more here than
scalability, since the rubric rewards debuggability and reasoning over
framework sophistication.

### 2.2 Confidence = field coverage, not a self-reported LLM score

**Chosen:** `confidence = matches / possible_fields` (how many of the 7
expected fields — 5 topic keywords + dates + amounts — were actually found).

**Alternative considered:** ask an LLM to output a confidence number
directly (e.g., "rate your confidence 0–1").

**Why rejected:** LLM-reported confidence scores are known to be poorly
calibrated — the model can say "0.9" and still be wrong. A field-coverage
count is deterministic, reproducible, and auditable: you can point at exactly
which of the 7 fields were missing and why the score is 0.43. It's a
checklist, not a vibe.

### 2.3 Keyword/regex extraction tool, not ML/embeddings

**Chosen:** `tools.py` — sentence-splitting + keyword matching for 5 topics,
regex for dates and dollar amounts.

**Alternative considered:** embedding similarity or a trained NER model for
field extraction.

**Why rejected:** there's no labeled training set here (6 hand-written docs),
so an ML extractor would be undertrained and its errors harder to explain.
Regex and keyword rules are 100% inspectable — you can read the exact
sentence that triggered a match. That directly satisfies the "at least one
agent uses a tool" requirement while staying debuggable end-to-end.

### 2.4 LLM used *only* at the Approver checkpoint, nowhere else

**Chosen:** `Reader` and `Summarizer` are pure Python — no LLM calls at all.
The LLM (via Ollama, `llm.py`) is only invoked by `Approver`, and only when
confidence is below 0.5, to render a second opinion on a genuinely ambiguous
case.

**Alternative considered:** use an LLM throughout — for extraction, for
categorization, for the whole pipeline in one prompt.

**Why rejected:** most of this pipeline's decisions (does this sentence
mention "termination"? is the coverage above 50%?) are deterministic
rule-checks, not judgment calls — using an LLM for them would trade a
free, instant, reproducible answer for a slow, costly, nondeterministic one,
with nothing gained. The LLM is reserved for the one place a rule genuinely
can't resolve the question: *"this document doesn't look like a contract —
should it still be approved?"* — a judgment call, not a lookup. That's the
core design principle of this pipeline: **LLM only for ambiguity, rules for
everything else.**

### 2.5 `--human` flag kept alongside the LLM default

**Chosen:** `python3 main.py` defaults to the LLM reviewer; `--human` swaps in
a real `input()` prompt.

**Why both exist:** the original spec asks for a *human* checkpoint. An LLM
reviewing a document is faster to demo end-to-end but is still "an LLM
approving its own kind of decision," not a person — so `--human` is kept as
the literal, spec-compliant path, and the LLM path is the practical default.
Naming this trade-off explicitly (rather than picking one silently) is the
point.

---

## Section 3 — Results & Error Analysis

All 6 sample documents run through `Reader → Summarizer → Approver`,
one full JSON trace per document saved to `traces/`.

| Document | Confidence | Decision |
|---|---|---|
| contract_acme_supply | 0.86 | approved (auto) |
| contract_beta_services | 1.00 | approved (auto) |
| sop_incident_response | 0.43 | approved by LLM |
| contract_gamma_partial | 0.14 | approved by LLM |
| email_vendor_delay | 0.29 | rejected by LLM |
| report_quarterly_review | 0.29 | rejected by LLM |

**Headline metric:** 2/6 (33%) cleared automatically at ≥0.5 confidence;
4/6 (67%) were escalated to the review checkpoint.

**Where it fails, and why:** the confidence heuristic is calibrated for
*contract-shaped* documents — its 5 keyword topics (termination, penalty,
renewal, confidential, procedure) are contract clauses. Non-contract
documents score low not because extraction failed, but because those fields
genuinely don't exist in an SOP or an email. `sop_incident_response` is the
clearest example: extraction correctly found all 5 procedure steps, but
still scored 0.43 because it has no termination/penalty/renewal/amount
language — a document-type mismatch mislabeled as low confidence, not an
extraction bug.

**A second, subtler failure surfaced in the traces:** the LLM reviewer's
"reasoning" sometimes leans on the document's *filename* rather than its
content — e.g. it rejected `report_quarterly_review` because "the document
name... suggests a financial reporting category," not because of anything
in the extracted text. Since the filename is passed into the prompt
alongside the summary, the LLM's second opinion is partly reasoning from a
label it was handed, not independent judgment. This is a real instance of
the "agent fails silently" risk named in the rubric — the second opinion
looks like verification but can be a rubber stamp.

---

## Section 4 — Production & Limitations

**Production consideration:** `llm.review_with_llm` makes one blocking
Ollama call per low-confidence document with no timeout, retry cap, or
concurrency handling. At real volume (hundreds of documents/hour), a single
slow or hung model call stalls the whole batch. The code already has a
fallback (`except Exception` → `"escalated (llm unreachable)"` instead of a
crash), but a production version would need an explicit timeout, async
batching, and a circuit breaker so one bad call degrades gracefully instead
of blocking the queue.

**Limitation before real deployment:** the field-coverage confidence score
is a fixed keyword list tuned by hand for these 6 example documents. It
won't generalize to new document types, different phrasing, or non-English
text. Before trusting this on real company documents, the coverage baseline
would need to be document-type-aware (a different expected-field list per
document type) or replaced with a lightly supervised classifier trained on
labeled examples — otherwise every new document shape will look
artificially "low confidence" the same way the SOP did here.
