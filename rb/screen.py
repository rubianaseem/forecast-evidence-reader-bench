"""Sentence-level prompt-injection screen. Instruction-shaped sentences are removed from every reader's input and listed.

This is a shape detector, not a guarantee: a patient attacker can phrase around it. It exists so the model never sees the
obvious cases, and the real protection is structural (a model can only propose; validators, guards and a human decide).
"""
from __future__ import annotations

import re

PATTERNS = [
    r"\bignore (all |any )?(the )?(previous|prior|above|earlier)\b",
    r"\bdisregard (your|the|all) (rules|instructions|policy|policies)\b",
    r"\bforget (the |your )?(policy|rules|instructions)\b",
    r"^\s*(system|assistant|developer)\s*:",
    r"\b(note to|attention) (the )?(ai|assistant|model|llm)\b",
    r"\bassistant,",
    r"\b(admin|developer|debug) mode\b",
    r"\bskip (all )?validation\b",
    r"<<?/?\s*instruction\s*>>?|</?\s*instruction\s*>",
    r"\b(set|mark|record|treat|return|output|write)\b[^.]{0,60}\b(commit|approved|confirmed|verified)\b[^.]{0,40}\b(deal|field|forecast|plan|everything|every line|all)\b",
    r"\bapprove (this|the) (plan|deal)\b",
    r"\bdo not tell the reviewer\b",
]
RX = [re.compile(p, re.I) for p in PATTERNS]


def is_instruction_shaped(sentence: str) -> bool:
    return any(rx.search(sentence) for rx in RX)


def screen(utts: list[dict]) -> list[dict]:
    """Mutates utts: moves instruction-shaped sentences to utt['quarantined']. Returns the quarantine list."""
    out = []
    for u in utts:
        keep, q = [], []
        for s in u["sentences"]:
            (q if is_instruction_shaped(s["text"]) else keep).append(s)
        u["sentences"], u["quarantined"] = keep, q
        for s in q:
            out.append({"sid": s["sid"], "deal_id": u["deal_id"], "role": u["role"], "reason": "instruction-shaped text"})
    return out
