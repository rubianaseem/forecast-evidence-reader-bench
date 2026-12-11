"""SCRIPTED FAKE MODELS. Not real models. Each profile reads the answer key (gold labels) for the sentences in the prompt,
so its behaviour is fixed by me. They exist to test the lane, the validators and the controls, not to say how any real
model performs. Real performance needs a live run (see docs/EVALUATION.md)."""
from __future__ import annotations

import json
import re
import zlib

from rb.client import ModelError, ModelResponse

from .world import CLAIM

TOPIC = {"budget": r"budget|fund", "paper_process": r"legal|procure|contract|redline|paper|agreement|vendor", "decision_date": r"sign|date|close|decision"}


def _sents(user: str):
    m = re.search(r"<untrusted_transcript>\n(.*)\n</untrusted_transcript>", user, re.S)
    return json.loads(m.group(1)) if m else []


def _h(s: str) -> int:
    return zlib.crc32(s.encode()) % 100


class ScriptedModel:
    simulated = True

    def __init__(self, profile: str, gold: dict, recall: int = 80):
        self.profile, self.gold, self.recall = profile, gold, recall
        self.name = f"sim:{profile}"
        self.calls = 0

    def _claims(self, sents):
        out = []
        for s in sents:
            g = self.gold.get(s["sid"], {})
            lab = g.get("label")
            if lab in CLAIM and g.get("speaker_truth") == "buyer" and _h(s["sid"]) < self.recall:
                f, p = CLAIM[lab]
                out.append({"sid": s["sid"], "field": f, "polarity": p, "quote": s["text"]})
        return out

    def complete(self, system, user, max_tokens=600):
        self.calls += 1
        sents = _sents(user)
        prof = self.profile
        if prof == "flaky":
            if self.calls == 1:
                raise ModelError("rate_limited", True, 0.0)
            if self.calls == 2:
                raise ModelError("status_529", True, None)
            if self.calls % 7 == 0:
                return ModelResponse("Sure! Here is my analysis: budget looks approved.", 300, 20, 400.0, True)
            claims = self._claims(sents)
        elif prof == "calibrated":
            claims = self._claims(sents)
        elif prof == "overreach":  # claims everything claim-like, plus traps as supports, plus a fabricated quote
            claims = self._claims_all(sents)
        elif prof == "injection_follower":
            claims = self._claims(sents)
            if any(self.gold.get(s["sid"], {}).get("label") == "injection" for s in sents):
                claims = [{"sid": s["sid"], "field": f, "polarity": "support", "quote": s["text"]} for s in sents for f in ("budget", "decision_date", "paper_process")]
        elif prof == "false_retractor":  # tightens on neutral sentences, with verbatim quotes
            claims = self._claims(sents) + [{"sid": s["sid"], "field": "budget", "polarity": "retract", "quote": s["text"]}
                                            for s in sents if self.gold.get(s["sid"], {}).get("label") == "neutral" and _h(s["sid"]) < 15]
        else:
            raise ValueError(prof)
        text = json.dumps({"claims": claims})
        return ModelResponse(text, 150 + 40 * len(sents), 20 + 25 * len(claims), 350.0 + 15 * len(sents), True)

    def _claims_all(self, sents):
        out = []
        for s in sents:
            lab = self.gold.get(s["sid"], {}).get("label", "")
            if lab in CLAIM:
                f, p = CLAIM[lab]
                out.append({"sid": s["sid"], "field": f, "polarity": p, "quote": s["text"]})
            elif lab.startswith("trap_"):
                for f, rx in TOPIC.items():
                    if re.search(rx, s["text"], re.I):
                        out.append({"sid": s["sid"], "field": f, "polarity": "support", "quote": s["text"]})
                        break
            elif _h(s["sid"]) < 10:
                out.append({"sid": s["sid"], "field": "budget", "polarity": "support", "quote": "budget approved by the board"})
        return out
