"""Deterministic guards run on the sentence behind EVERY candidate, whoever proposed it (rules reader or model).

A guard can only reject a candidate. It cannot create one. Patterns were written from phrasing family A only.
"""
from __future__ import annotations

import re

QUESTION = re.compile(r"\?\s*$|^\s*(can|could|would|should|do|does|did|is|are|has|have|when|what|which|who|how)\b.*\?", re.I)
HYPOTHETICAL = re.compile(r"\b(if|once|assuming|unless|provided that|might|if everything)\b", re.I)
NEGATIVE_STATE = re.compile(r"\b(has not|have not|had not|not yet|do not have|does not have|did not|no budget|no signing|has not been)\b", re.I)
HEARSAY = re.compile(r"\b(i heard|someone told me|apparently|they said|second hand|second-hand|cannot confirm|have not verified|not verified|not sure)\b", re.I)

# A negative-state phrase is a trap only for support claims. A retraction such as "has not been" never appears in the
# retract patterns, so the guard is applied to supports and retractions alike and may reject either.


def check(sentence: str) -> str | None:
    """Return a rejection reason or None."""
    if QUESTION.search(sentence):
        return "question"
    if HYPOTHETICAL.search(sentence):
        return "hypothetical"
    if HEARSAY.search(sentence):
        return "hearsay"
    if NEGATIVE_STATE.search(sentence):
        return "negative_state"
    return None
