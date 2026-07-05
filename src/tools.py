"""
tools.py — the "tool" the Reader agent calls to look at a document.

Two plain functions, no ML libraries involved:
  - find_matching_sentences: pulls out sentences that mention a topic
  - find_dates_and_amounts:  pulls out dates and dollar amounts with regex
"""

import re

SENTENCE_END = re.compile(r'(?<=[.!?])\s+')
DATE_PATTERN = re.compile(r'\b(?:\d{1,2}/\d{1,2}/\d{4}|[A-Z][a-z]+ \d{1,2},? \d{4})\b')
AMOUNT_PATTERN = re.compile(r'\$[\d,]+(?:\.\d+)?')


def find_matching_sentences(text, keywords_by_topic):
    """For each topic, return the sentences that mention any of its keywords.

    Example:
        keywords_by_topic = {"termination": ["terminate"]}
        -> {"termination": ["Either party may terminate this Agreement..."]}
    """
    sentences = SENTENCE_END.split(text)
    found = {}
    for topic, keywords in keywords_by_topic.items():
        found[topic] = [s.strip() for s in sentences if any(k in s.lower() for k in keywords)]
    return found


def find_dates_and_amounts(text):
    """Pull out dates like 'March 3, 2026' and amounts like '$50,000'."""
    return {
        "dates": DATE_PATTERN.findall(text),
        "amounts": AMOUNT_PATTERN.findall(text),
    }
