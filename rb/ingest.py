"""Load deals and utterances, verify who spoke from the email identity (never from the typed rep tag), split into sentences.

Speaker roles come only from the platform or email-header identity:
  buyer      address domain equals the deal's account_domain exactly
  seller     address domain is in policy seller_domains
  unverified anything else: look-alike domains, free-mail, empty or non-ASCII addresses
The free-text rep_tag column ("BUYER", "REP") is read and ignored on purpose.
"""
from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

from .util import parse_day

DEAL_COLS = ["deal_id", "account", "account_domain", "rep_called_category", "amount"]
UTT_COLS = ["utt_id", "deal_id", "channel", "when", "turn", "speaker_name", "speaker_email", "rep_tag", "text"]
SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


class IngestError(Exception):
    pass


def read_csv(path, required):
    p = Path(path)
    if not p.exists():
        raise IngestError(f"missing file {p}")
    with open(p, newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        missing = [c for c in required if c not in (rd.fieldnames or [])]
        if missing:
            raise IngestError(f"{p.name}: missing columns {missing}")
        return [dict(r) for r in rd]


def norm_text(t: str) -> str:
    t = unicodedata.normalize("NFC", t or "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in t.split("\n")).strip()


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SPLIT.split(text) if s and s.strip()]


def email_domain(addr: str) -> str:
    a = (addr or "").strip()
    if "@" not in a or any(ord(c) > 127 for c in a) or " " in a:
        return ""
    return a.rsplit("@", 1)[1].lower()


def speaker_role(addr: str, account_domain: str, seller_domains: list[str]) -> str:
    d = email_domain(addr)
    if not d:
        return "unverified"
    if d == (account_domain or "").strip().lower():
        return "buyer"
    if d in seller_domains:
        return "seller"
    return "unverified"


def load(deals_csv, utts_csv, policy: dict) -> dict:
    deals_raw = read_csv(deals_csv, DEAL_COLS)
    utts_raw = read_csv(utts_csv, UTT_COLS)
    issues, deals = [], {}
    for r in deals_raw:
        did = (r["deal_id"] or "").strip()
        if not did or did in deals:
            issues.append({"kind": "bad_or_duplicate_deal", "deal_id": did})
            continue
        r["account_domain"] = (r["account_domain"] or "").strip().lower()
        deals[did] = r
    seen, utts = set(), []
    for r in utts_raw:
        uid = (r["utt_id"] or "").strip()
        if not uid or uid in seen:
            issues.append({"kind": "duplicate_or_empty_utt_id", "utt_id": uid})
            continue
        seen.add(uid)
        if r["deal_id"] not in deals:
            issues.append({"kind": "unknown_deal", "utt_id": uid})
            continue
        day = parse_day(r["when"])
        if day is None:
            issues.append({"kind": "bad_date", "utt_id": uid})
            continue
        try:
            turn = int(r["turn"])
        except (TypeError, ValueError):
            turn = 0
        deal = deals[r["deal_id"]]
        role = speaker_role(r["speaker_email"], deal["account_domain"], policy["seller_domains"])
        text = norm_text(r["text"])
        utts.append({"utt_id": uid, "deal_id": r["deal_id"], "channel": (r["channel"] or "").strip().lower(), "day": day,
                     "turn": turn, "speaker_email": (r["speaker_email"] or "").strip(), "role": role, "text": text,
                     "sentences": [{"sid": f"{uid}#{i}", "text": s} for i, s in enumerate(sentences(text))]})
    utts.sort(key=lambda u: (u["deal_id"], u["day"], u["turn"], u["utt_id"]))
    return {"deals": deals, "utts": utts, "issues": issues}
