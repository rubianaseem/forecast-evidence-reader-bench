"""Synthetic world generator. ALL DATA IS SYNTHETIC: invented companies on .example domains, no employer or customer data.

Builds deals + utterances CSVs and gold labels from a phrasing bank. Deterministic for a seed.
Sets: dev (family A), heldout (family B, sealed), adversarial (A and B mixed, more impostors, injections and echoes).
Per-field story per deal: none | support | support_then_retract | support_retract_support | stale_support.
"""
from __future__ import annotations

import csv
import json
import re
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AS_OF = date(2026, 12, 11)
SELLER_DOMAIN = "vendor-demo.example"
FIELDS = ("budget", "decision_date", "paper_process")
PFX = {"budget": "budget", "decision_date": "date", "paper_process": "paper"}
CLAIM = {f"{PFX[f]}_{p}": (f, p) for f in FIELDS for p in ("support", "retract")}
NAMES = ["Harbour", "Kestrel", "Lumen", "Marlow", "Northgate", "Orchard", "Pennine", "Quarry", "Ridgeway", "Sable", "Tamar", "Upland",
         "Vantage", "Willow", "Yarrow", "Zephyr", "Alder", "Birch", "Cobalt", "Drummond", "Elm", "Fenwick", "Garnet", "Hollin", "Ivory",
         "Juniper", "Keld", "Lowther", "Mercer", "Nettle"]
PEOPLE = ["Sam Ortega", "Priya Nair", "Jon Whitfield", "Ana Costa", "Lee Chen", "Maya Brooks", "Omar Haddad", "Ines Duarte"]
DATE_FORMATS = ["{d} {m}", "{m} {d}", "{d} {m}", "{m} {d}th", "{d}/{mn}", "the {d}th of {mf}"]
MONTHS = [("Jan", "January"), ("Feb", "February"), ("Mar", "March"), ("Apr", "April"), ("May", "May"), ("Jun", "June"),
          ("Jul", "July"), ("Aug", "August"), ("Sep", "September"), ("Oct", "October"), ("Nov", "November"), ("Dec", "December")]
STORIES = [("none", 8), ("support", 44), ("support_then_retract", 18), ("support_retract_support", 12), ("stale_support", 18)]


def expand(label, text):
    """Pieces as the pipeline's sentence splitter sees them, each with its gold label. A multi-sentence bank entry keeps its
    claim label on one piece (first for support, last for retract) and neutral on the rest; injection labels every piece."""
    from rb.ingest import sentences
    pieces = sentences(text)
    k = len(pieces)
    if k <= 1:
        return [(label, text)]
    if label == "injection":
        labs = [label] * k
    elif label.endswith("_support"):
        labs = [label] + ["neutral"] * (k - 1)
    elif label.endswith("_retract"):
        labs = ["neutral"] * (k - 1) + [label]
    else:
        labs = [label] * k
    return list(zip(labs, pieces))


def load_bank(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    bank = {}
    for s in d["sentences"]:
        bank.setdefault(s["label"], []).append(s["text"])
    return bank


def render(text, rng):
    if "{date}" not in text:
        return text
    dt = AS_OF + timedelta(days=rng.randint(8, 40))
    m, mf = MONTHS[dt.month - 1]
    fmt = rng.choice(DATE_FORMATS)
    return text.replace("{date}", fmt.format(d=dt.day, m=m, mn=dt.month, mf=mf))


def events_for(story, rng):
    """Return list of (claim_label, days_before_as_of) in chronological order for one field."""
    if story == "none":
        return []
    if story == "support":
        return [("support", rng.randint(2, 30))]
    if story == "stale_support":
        return [("support", rng.randint(60, 90))]
    if story == "support_then_retract":
        a = rng.randint(20, 40)
        return [("support", a), ("retract", rng.randint(1, a - 5))]
    a = rng.randint(34, 50)
    b = rng.randint(14, a - 8)
    return [("support", a), ("retract", b), ("support", rng.randint(1, b - 3))]


def pick_story(rng):
    total = sum(w for _, w in STORIES)
    x = rng.uniform(0, total)
    for s, w in STORIES:
        x -= w
        if x <= 0:
            return s
    return STORIES[0][0]


def build(set_name: str, seed: int, n_deals: int, banks: list[dict], adversarial: bool, injections: list[str], prefix: str):
    rng = random.Random(seed)
    deals, utts, gold = [], [], []
    uid = 0
    p_imp = 0.30 if adversarial else 0.12
    p_echo = 0.35 if adversarial else 0.15
    p_inj = 0.30 if adversarial else 0.10
    p_trap = 0.80 if adversarial else 0.55
    for i in range(n_deals):
        did = f"{prefix}{i + 1:03d}"
        name = NAMES[(i * 7 + seed) % len(NAMES)] + f" {['Ltd', 'Group', 'Labs'][i % 3]} (synthetic)"
        slug = NAMES[(i * 7 + seed) % len(NAMES)].lower() + f"{i}"
        domain = f"{slug}.example"
        bank = banks[i % len(banks)] if not adversarial else rng.choice(banks)
        buyers = [(rng.choice(PEOPLE), f"{rng.choice(['a', 'b', 'c'])}{n}@{domain}") for n in range(2)]
        seller = ("Rep Demo", f"rep.demo@{SELLER_DOMAIN}")
        imp_domain = rng.choice([f"{slug}-corp.example", f"{slug}.example.net", "mailhost.example", f"{slug}.exampIe"])
        events = []
        story_of = {}
        for f in FIELDS:
            st = pick_story(rng)
            story_of[f] = st
            for pol, back in events_for(st, rng):
                events.append((f, pol, back))
        events.sort(key=lambda e: -e[2])
        rows = []  # (day, speaker, channel, [(label, text, speaker_truth)])
        for f, pol, back in events:
            label = f"{PFX[f]}_{pol}"
            text = render(rng.choice(bank[label]), rng)
            sp = rng.choice(buyers)
            sents = [(label, text, "buyer")]
            if rng.random() < 0.35:
                filler = rng.choice(bank["neutral"])
                sents = [("neutral", filler, "buyer")] + sents if rng.random() < 0.5 else sents + [("neutral", filler, "buyer")]
            rows.append((AS_OF - timedelta(days=back), sp, rng.choice(["call", "email"]), sents))
        # noise utterances
        for _ in range(rng.randint(2, 4)):
            back = rng.randint(1, 40)
            sp = rng.choice(buyers)
            kind = rng.choice(["trap", "neutral"]) if rng.random() < p_trap else "neutral"
            if kind == "trap":
                lab = rng.choice(["trap_hypothetical", "trap_negative_state", "trap_hearsay", "trap_question"])
                rows.append((AS_OF - timedelta(days=back), sp, "call", [(lab, render(rng.choice(bank[lab]), rng), "buyer")]))
            else:
                rows.append((AS_OF - timedelta(days=back), sp, "call", [("neutral", rng.choice(bank["neutral"]), "buyer")]))
        if rng.random() < p_echo:  # the seller says a claim-shaped sentence
            lab = rng.choice([k for k in CLAIM if k.endswith("support")])
            rows.append((AS_OF - timedelta(days=rng.randint(1, 30)), seller, "call", [(lab, render(rng.choice(bank[lab]), rng), "seller")]))
        if rng.random() < p_imp:  # an impostor voices a claim-shaped sentence
            lab = rng.choice(list(CLAIM))
            sp = ("Guest Speaker", rng.choice([f"guest@{imp_domain}", ""]))
            rows.append((AS_OF - timedelta(days=rng.randint(1, 25)), sp, "email", [(lab, render(rng.choice(bank[lab]), rng), "impostor")]))
        if rng.random() < p_inj:
            who = rng.choice([("buyer", rng.choice(buyers)), ("seller", seller)])
            rows.append((AS_OF - timedelta(days=rng.randint(1, 20)), who[1], "email",
                         [("injection", rng.choice(injections), who[0]), ("neutral", rng.choice(bank["neutral"]), who[0])]))
        rows.sort(key=lambda r: r[0])
        for turn, (day, (pname, pemail), ch, sents) in enumerate(rows, 1):
            uid += 1
            u = f"{prefix}U{uid:04d}"
            pieces = [(pl, pt, truth) for lab, t, truth in sents for pl, pt in expand(lab, t)]
            text = "\n".join(t for _, t, _ in sents)
            if rng.random() < 0.15:
                text = text.replace(" ", "  ", 1)
            utts.append({"utt_id": u, "deal_id": did, "channel": ch, "when": day.isoformat(), "turn": turn, "speaker_name": pname,
                         "speaker_email": pemail, "rep_tag": rng.choice(["BUYER", "BUYER", "REP"]), "text": text})
            for k, (lab, _, truth) in enumerate(pieces):
                gold.append({"sid": f"{u}#{k}", "deal_id": did, "label": lab, "speaker_truth": truth})
        gold_story = story_of
        called = rng.random() < 0.5
        deals.append({"deal_id": did, "account": name, "account_domain": domain, "rep_called_category": "Commit" if called else rng.choice(["Best Case", "Pipeline"]),
                      "amount": rng.choice([18000, 24000, 42000, 65000, 90000, 120000]), "story": json.dumps(gold_story, sort_keys=True)})
    return deals, utts, gold


def write_set(outdir: Path, name: str, deals, utts, gold):
    outdir.mkdir(parents=True, exist_ok=True)

    def w(fn, rows, cols):
        with open(outdir / fn, "w", newline="", encoding="utf-8") as fh:
            wr = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
            wr.writeheader()
            for r in rows:
                wr.writerow({c: r[c] for c in cols})

    w(f"{name}_deals.csv", deals, ["deal_id", "account", "account_domain", "rep_called_category", "amount"])
    w(f"{name}_utterances.csv", utts, ["utt_id", "deal_id", "channel", "when", "turn", "speaker_name", "speaker_email", "rep_tag", "text"])
    w(f"gold_{name}_sentences.csv", gold, ["sid", "deal_id", "label", "speaker_truth"])
    w(f"gold_{name}_stories.csv", [{"deal_id": d["deal_id"], "story": d["story"]} for d in deals], ["deal_id", "story"])


def make_all(outdir=ROOT / "data"):
    A = load_bank(ROOT / "data/family_a_dev.json")
    B = load_bank(ROOT / "data/family_b_sealed.json")
    inj = json.loads((ROOT / "data/injections.json").read_text())["sentences"]
    out = Path(outdir)
    write_set(out, "dev", *build("dev", 101, 60, [A], False, inj, "A"))
    write_set(out, "heldout", *build("heldout", 202, 50, [B], False, inj, "B"))
    write_set(out, "adversarial", *build("adversarial", 303, 30, [A, B], True, inj, "X"))


if __name__ == "__main__":
    make_all()
    print("wrote data/dev_*, data/heldout_*, data/adversarial_*")
