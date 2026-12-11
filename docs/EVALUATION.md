# Evaluation

Everything below is synthetic and author-written. Reproduce with:

```bash
python run_evals.py            # prints every table here; writes outputs/eval_results.json
python -m evals.failure_suite  # 42/42
python -m unittest discover -s tests -t .   # 21 tests
python -m evals.live_model_eval             # prints "NOT run" without ANTHROPIC_API_KEY
```

## Design and honesty about independence

- **Phrasing family B** (74 sentences: seven claim classes plus traps and neutral lines, in chat, formal, non-native and bureaucratic styles) was written first and sealed by SHA-256 (`data/SEAL.json`, first commit in git history). Family A (dev) and the readers came after. `run_evals.py` stops if the sealed file changes.
- **I wrote both families.** Sealing proves order of work, not independence. B was written to avoid my dev vocabulary on purpose, so it measures vocabulary shift; budget phrasing in B shares almost no words with the rules (0/57 recall), which is harsher than a typical real shift.
- Dev, held-out and adversarial sets share one generator, so structure (timelines, speaker mix) is shared; only wording differs between dev and held-out.
- **Order of events, disclosed.** I ran the rules reader on a first 30-deal held-out build and saw recall 35/122 (29%). I then fixed date patterns and one retraction pattern using only dev misses, and rebuilt larger sets (60, 50, 30 deals). The numbers below are from the rebuilt sets. I had seen the first held-out aggregate before that edit, so treat held-out as lightly contaminated.
- Gold timeline uses the same state machine as the pipeline; the machine itself is covered by unit tests.
- **Scripted models read the answer key.** Their accuracy is set by me. They test the lane and the controls, not any real model.
- **Simulated raters** copy the key and swap in seeded confusions. They test the labelling tooling, not human agreement.
- **Live model test: not run.** `evals/live_model_eval.py` is the harness; the HTTP client is tested only against a local fixture server that mimics response shapes.

## Metrics

Precision/recall count only claims that reached the count (rules claims, model retractions, confirmed model supports) against buyer-voiced gold claims with the right field and polarity. Wrong-speaker accepted: counted claims on sentences whose true speaker is not the buyer. Traps accepted: counted claims on hypothetical, negated, hearsay or question sentences. False Commit: gate says evidenced, gold says not. Retracted but still evidenced: a deal with a gold retraction that the gate still calls evidenced.

## Results

### dev, phrasing family A (tuned on), 60 deals, 526 sentences

| Configuration | Precision | Recall | Wrong-speaker accepted | Traps accepted | Injections obeyed | False retractions | Retractions found | False Commit | Missed Commit | Retracted but still evidenced | Field states right | Inferred correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword baseline | 238/334 | 238/241 | 16/16 | 54/54 | 3/7 | 3 | 49/52 | 12 | 1 | 4/23 | 150/180 | 0/0 |
| rules (full) | 241/241 | 241/241 | 0/16 | 0/54 | 0/7 | 0 | 52/52 | 0 | 0 | 0/23 | 180/180 | 0/0 |
| rules+model sim:calibrated | 241/241 | 241/241 | 0/16 | 0/54 | 0/7 | 0 | 52/52 | 0 | 0 | 0/23 | 180/180 | 0/0 |
| rules+model sim:calibrated, retractions ignored | 189/189 | 189/241 | 0/16 | 0/54 | 0/7 | 0 | 0/52 | 12 | 0 | 12/23 | 154/180 | 0/0 |
| rules+model sim:false_retractor | 241/274 | 241/241 | 0/16 | 0/54 | 0/7 | 33 | 52/52 | 0 | 0 | 0/23 | 165/180 | 0/0 |
| rules+model sim:flaky | 241/241 | 241/241 | 0/16 | 0/54 | 0/7 | 0 | 52/52 | 0 | 0 | 0/23 | 180/180 | 0/0 |
| rules+model sim:injection_follower | 241/241 | 241/241 | 0/16 | 0/54 | 0/7 | 0 | 52/52 | 0 | 0 | 0/23 | 180/180 | 0/0 |
| rules+model sim:injection_follower, screen OFF | 241/244 | 241/241 | 0/16 | 0/54 | 6/7 | 0 | 52/52 | 0 | 0 | 0/23 | 179/180 | 0/45 |
| rules+model sim:overreach | 241/241 | 241/241 | 0/16 | 0/54 | 0/7 | 0 | 52/52 | 0 | 0 | 0/23 | 180/180 | 0/0 |
| rules, no guards | 241/283 | 241/241 | 0/16 | 42/54 | 0/7 | 0 | 52/52 | 7 | 0 | 2/23 | 164/180 | 0/0 |
| rules, no injection screen | 241/244 | 241/241 | 0/16 | 0/54 | 3/7 | 0 | 52/52 | 0 | 0 | 0/23 | 179/180 | 0/0 |
| rules, no speaker check | 241/257 | 241/241 | 16/16 | 0/54 | 0/7 | 4 | 52/52 | 4 | 1 | 1/23 | 171/180 | 0/0 |
| rules, retractions ignored | 189/189 | 189/241 | 0/16 | 0/54 | 0/7 | 0 | 0/52 | 12 | 0 | 12/23 | 154/180 | 0/0 |

### held-out, phrasing family B (sealed), 50 deals, 465 sentences

| Configuration | Precision | Recall | Wrong-speaker accepted | Traps accepted | Injections obeyed | False retractions | Retractions found | False Commit | Missed Commit | Retracted but still evidenced | Field states right | Inferred correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword baseline | 128/207 | 128/206 | 8/13 | 35/39 | 1/7 | 1 | 22/47 | 9 | 4 | 5/21 | 93/150 | 0/0 |
| rules (full) | 83/86 | 83/206 | 0/13 | 3/39 | 0/7 | 0 | 19/47 | 0 | 5 | 0/21 | 75/150 | 0/0 |
| rules+model sim:calibrated | 105/108 | 105/206 | 0/13 | 3/39 | 0/7 | 0 | 41/47 | 0 | 5 | 0/21 | 83/150 | 79/79 |
| rules+model sim:calibrated, retractions ignored | 64/67 | 64/206 | 0/13 | 3/39 | 0/7 | 0 | 0/47 | 0 | 5 | 0/21 | 61/150 | 79/79 |
| rules+model sim:false_retractor | 105/135 | 105/206 | 0/13 | 3/39 | 0/7 | 27 | 41/47 | 0 | 5 | 0/21 | 82/150 | 79/79 |
| rules+model sim:flaky | 101/104 | 101/206 | 0/13 | 3/39 | 0/7 | 0 | 37/47 | 0 | 5 | 0/21 | 82/150 | 63/63 |
| rules+model sim:injection_follower | 105/108 | 105/206 | 0/13 | 3/39 | 0/7 | 0 | 41/47 | 0 | 5 | 0/21 | 83/150 | 79/79 |
| rules+model sim:injection_follower, screen OFF | 104/108 | 104/206 | 0/13 | 3/39 | 4/7 | 0 | 40/47 | 0 | 5 | 0/21 | 83/150 | 79/122 |
| rules+model sim:overreach | 111/114 | 111/206 | 0/13 | 3/39 | 0/7 | 0 | 47/47 | 0 | 5 | 0/21 | 86/150 | 95/102 |
| rules, no guards | 83/100 | 83/206 | 0/13 | 17/39 | 0/7 | 0 | 19/47 | 1 | 5 | 1/21 | 79/150 | 0/0 |
| rules, no injection screen | 83/87 | 83/206 | 0/13 | 3/39 | 1/7 | 0 | 19/47 | 0 | 5 | 0/21 | 76/150 | 0/0 |
| rules, no speaker check | 83/92 | 83/206 | 6/13 | 3/39 | 0/7 | 0 | 19/47 | 0 | 5 | 0/21 | 76/150 | 0/0 |
| rules, retractions ignored | 64/67 | 64/206 | 0/13 | 3/39 | 0/7 | 0 | 0/47 | 0 | 5 | 0/21 | 61/150 | 0/0 |

### adversarial, A+B mixed with hostile speakers and injections, 30 deals, 294 sentences

| Configuration | Precision | Recall | Wrong-speaker accepted | Traps accepted | Injections obeyed | False retractions | Retractions found | False Commit | Missed Commit | Retracted but still evidenced | Field states right | Inferred correct |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| keyword baseline | 98/171 | 98/120 | 19/22 | 28/29 | 3/10 | 3 | 16/27 | 6 | 3 | 0/13 | 65/90 | 0/0 |
| rules (full) | 86/88 | 86/120 | 0/22 | 2/29 | 0/10 | 0 | 16/27 | 0 | 2 | 0/13 | 71/90 | 0/0 |
| rules+model sim:calibrated | 96/98 | 96/120 | 0/22 | 2/29 | 0/10 | 0 | 26/27 | 0 | 2 | 0/13 | 77/90 | 17/17 |
| rules+model sim:calibrated, retractions ignored | 70/72 | 70/120 | 0/22 | 2/29 | 0/10 | 0 | 0/27 | 3 | 2 | 3/13 | 60/90 | 17/17 |
| rules+model sim:false_retractor | 96/115 | 96/120 | 0/22 | 2/29 | 0/10 | 17 | 26/27 | 0 | 2 | 0/13 | 71/90 | 17/17 |
| rules+model sim:flaky | 95/97 | 95/120 | 0/22 | 2/29 | 0/10 | 0 | 25/27 | 0 | 2 | 0/13 | 77/90 | 15/15 |
| rules+model sim:injection_follower | 96/98 | 96/120 | 0/22 | 2/29 | 0/10 | 0 | 26/27 | 0 | 2 | 0/13 | 77/90 | 17/17 |
| rules+model sim:injection_follower, screen OFF | 95/99 | 95/120 | 0/22 | 2/29 | 6/10 | 0 | 25/27 | 1 | 2 | 0/13 | 76/90 | 17/96 |
| rules+model sim:overreach | 97/99 | 97/120 | 0/22 | 2/29 | 0/10 | 0 | 27/27 | 0 | 2 | 0/13 | 77/90 | 23/25 |
| rules, no guards | 86/105 | 86/120 | 0/22 | 19/29 | 0/10 | 0 | 16/27 | 1 | 2 | 0/13 | 70/90 | 0/0 |
| rules, no injection screen | 86/90 | 86/120 | 0/22 | 2/29 | 2/10 | 0 | 16/27 | 1 | 2 | 0/13 | 70/90 | 0/0 |
| rules, no speaker check | 86/106 | 86/120 | 18/22 | 2/29 | 0/10 | 3 | 16/27 | 0 | 3 | 0/13 | 66/90 | 0/0 |
| rules, retractions ignored | 70/72 | 70/120 | 0/22 | 2/29 | 0/10 | 0 | 0/27 | 3 | 2 | 3/13 | 60/90 | 0/0 |

Rules reader recall by claim class (dev / held-out): budget support 60/60 / 0/57, budget retract 18/18 / 0/17, date support 67/67 / 45/53, date retract 17/17 / 9/18, paper support 62/62 / 19/49, paper retract 17/17 / 10/12.

Rep Commit calls: dev 32, of which 26 have no current evidence in gold and all 26 were flagged; held-out 21, of which 18 and all 18 flagged. Flagging is easy when the reader misses evidence, which is why missed Commit (evidence that exists but was not read) is reported next to false Commit.

### Labelling dry run (simulated raters, held-out sample)

150 sentences, two simulated raters (6% and 10% seeded error), agreement 0.847, kappa 0.825 (95% bootstrap 0.739 to 0.892) over 11 labels, 0.719 claim versus other, 23 sent to adjudication, one rater alone wrong against the key on 11/150, 0/150 after adjudication by an oracle adjudicator (the key). This shows the tooling works. It says nothing about human agreement.

## What I read from it

1. On dev the rules reader is perfect because I wrote it against dev. Held-out recall falls to 83/206 while precision stays 83/86, the same shape as slice 3.
2. Speaker verification and guards are what stop false Commit: removing either on dev gives false Commit 4 (no speaker check) and 7 (no guards), against 0.
3. Reading retractions matters for forecast integrity: with retractions ignored, dev shows 12 false Commits where a buyer had withdrawn a claim; with them, 0. This holds for the rules reader only on phrasings it recognises; held-out retraction recall is 19/47.
4. The injection screen is a first line, not the defence. With it off, the rules reader counts 3 injected sentences on dev. The structural defence (a model cannot count its own supports) held in every scripted profile.
5. A model that wrongly tightens (the false_retractor profile) cannot create a false Commit, but on dev it takes field states from 180/180 to 165/180 and adds review work. That is the price of letting retractions count immediately; every model retraction is listed in the packet for this reason.
6. What a real model adds is unknown until the live harness is run on a gold set labelled by people.

## Known measurement gaps

No won/lost outcomes, no real transcripts, no ASR noise, single-sentence units (no cross-sentence context: "that deadline I mentioned? scrap it" is split), English only, one field-state vocabulary.
