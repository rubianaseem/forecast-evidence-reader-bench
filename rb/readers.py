"""Deterministic readers. Each returns candidates: {sid, field, polarity, quote, reader}.

keyword_reader  naive baseline: topic words, no speaker check, no guards.
rules_reader    patterns written from phrasing family A only (data/family_a_dev.json); retract is tested before support.
"""
from __future__ import annotations

import re

MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
ORD = r"(?:st|nd|rd|th)?"
DATE = re.compile(rf"\b\d{{1,2}}{ORD}\s+(?:of\s+)?{MONTHS}\b|\b{MONTHS}\s+\d{{1,2}}{ORD}\b|\b\d{{1,2}}/\d{{1,2}}\b", re.I)

BUDGET_TOPIC = r"\b(budget|funding|funds?)\b"
PAPER_TOPIC = r"\b(legal|procurement|contract|redlines|paperwork|agreement|vendor onboarding)\b"
DATE_TOPIC = r"\b(sign|signing|signature|signed|close|decision|timeline)\b"
RETRACT_WORDS = r"\b(frozen|freeze|cancel+ed|withdr\w+|cut back|paused|stopped|halted|suspended|on hold|postponed|pushed|slipped|delayed|moved)\b"

RULES = {
    ("budget", "retract"): [
        rf"{BUDGET_TOPIC}.*\b(frozen|cancel+ed|withdr\w+|cut back|no longer available)\b",
        r"\blost the budget\b", r"\bwithdrew the budget\b"],
    ("budget", "support"): [
        rf"{BUDGET_TOPIC}.*\b(approved|allocated|confirmed|secured)\b",
        r"\b(approved|secured)\b.*\bbudget\b", r"\bsigned off the budget\b"],
    ("decision_date", "retract"): [
        rf"{DATE_TOPIC}.*\b(postponed|pushed|slipped|delayed|cancel+ed|moved)\b",
        r"\b(postponed|pushed|slipped|delayed)\b.*\b(date|decision|signing|signature)\b",
        r"\bmoved\b.*\b(date|decision|signing|signature)\b"],
    ("paper_process", "retract"): [
        rf"{PAPER_TOPIC}.*\b(paused|stopped|halted|suspended|on hold|cancel+ed)\b",
        r"\b(cancel+ed|paused|stopped|halted)\b.*\b(procurement|contract review|review|process)\b"],
    ("paper_process", "support"): [
        rf"{PAPER_TOPIC}.*\b(started|begun|began|reviewing|review|in progress|sent)\b",
        r"\bsent the contract to legal\b"],
}
RX = {k: [re.compile(p, re.I) for p in v] for k, v in RULES.items()}
ORDER = [("budget", "retract"), ("decision_date", "retract"), ("paper_process", "retract"),
         ("budget", "support"), ("paper_process", "support")]


def keyword_reader(sentence_rows: list[dict]) -> list[dict]:
    out = []
    for s in sentence_rows:
        t = s["text"]
        retract = bool(re.search(RETRACT_WORDS, t, re.I))
        for field, topic in (("budget", BUDGET_TOPIC), ("paper_process", PAPER_TOPIC), ("decision_date", DATE_TOPIC)):
            if re.search(topic, t, re.I):
                out.append({"sid": s["sid"], "field": field, "polarity": "retract" if retract else "support", "quote": t, "reader": "keyword"})
    return out


def rules_reader(sentence_rows: list[dict]) -> list[dict]:
    out = []
    for s in sentence_rows:
        t = s["text"]
        hit = None
        for key in ORDER:
            if any(rx.search(t) for rx in RX[key]):
                hit = key
                break
        if hit is None and DATE.search(t) and re.search(DATE_TOPIC, t, re.I):
            hit = ("decision_date", "support")
        if hit:
            out.append({"sid": s["sid"], "field": hit[0], "polarity": hit[1], "quote": t, "reader": "rules"})
    return out
