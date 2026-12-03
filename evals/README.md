# Evaluation

Does ACCP actually find continuity errors, and does it leave correct prose alone? This folder
answers that with numbers instead of a demo.

## The set

One small fictional world (the *Glass Meridian* from the demo), a [rulebook of 10 rules](dataset.json),
and [10 short drafts](cases/) written against it:

| Kind | Drafts | What it tests |
|---|---|---|
| clean | 2 | No errors at all, but full of **traps**: passages that touch a rule without breaking it (Maren ties a knot one-handed; the glass wakes *at dusk*; Ansel recites a psalm without opening the book). Flagging one is a false positive. |
| explicit | 3 | One plain contradiction each: Maren uses the hand she lost; glass shines at noon; a caravan crossed the impassable road. |
| inferred | 3 | The contradiction has to be worked out: Ansel *reads a letter aloud* (he can't read); "thirty years" since the sea left (it was eleven); a letter from Maren's father (he drowned). |
| multiple | 2 | Two or three contradictions in one scene, plus a trap. |

Every planted contradiction is annotated with its rule and the sentence(s) that break it, and every
annotation is checked to appear verbatim in its draft (`tests/evals/test_scoring.py`, run in CI).

## Scoring

A conflict is a **hit** only if it cites the right rule **and** quotes the right sentence. Each
other conflict is labelled so false positives can be read, not just counted: *wrong rule* (right
sentence, wrong rule), *trap*, or *unexpected*. A second note about a violation already found is a
*duplicate* and counts neither way. Quote accuracy is reported separately as the share of
conflicts whose quote appears word for word in the draft, which is what the product's
`passage_verified` flag measures.

Generation runs at temperature 0.1, so each draft is analysed several times and the spread is
reported.

## Results

Baseline, `gemini-2.5-flash-lite`, 2026-12-03 ([full results](results/2026-12-03-gemini-2.5-flash-lite.md),
21 completed analyses):

| Metric | Result |
|---|---|
| Recall: right rule and right sentence | **59%** (13 of 22 planted contradictions) |
| Precision | **31%** (17 of 29 false positives were traps) |
| Quotes found verbatim in the draft | **95%** of 42 conflicts |
| Median analysis time | 4 s |

What it says:

- **Explicit contradictions are reliable.** The lost hand, the glass at noon, the caravan and the
  misplaced town were found every time.
- **Inferred ones mostly are not.** Ansel reading a letter aloud (he can't read), a letter from
  Maren's dead father, a brother of the Quiet Order saying a dead man's name, and a monk drawing a
  knife: 0 of 2 each. The model seems to match wording against rules more than it reasons from them.
- **It over-flags.** Most false positives are the traps: "Maren tied the mule one-handed" was flagged as
  a breach of *lost her left hand* in every completed run. A model that cannot tell "uses her one
  hand" from "uses the hand she lost" is not ready to be trusted unreviewed, which is why the product
  shows every conflict as a margin note for a person to accept or "stet".
- **Grounding works.** Nearly every quote was real, and the validation layer caught one runaway
  generation (truncated JSON) instead of storing a broken report.

This is the baseline to beat. The obvious next experiments are a stronger model and a prompt that
asks the model to rule out the consistent reading before flagging, and the eval makes each one a
measured change instead of a guess.

## Run it

```bash
docker compose up -d
python -m evals.run_eval --runs 3     # stdlib only; no venv needed
```

It goes through the public API exactly as the web app does (register, project, rules, upload,
wait for `READY`, analyse, poll), so it measures the whole pipeline, not just the prompt. It costs
one Gemini generation per draft per run, plus embeddings at upload. **The free tier allows 20
generate requests per day per model**, so on a free key use `--runs 1` (10 calls) per day, or a
paid key (30 calls of this size cost a cent or two). Failed analyses are listed and never scored as
"found nothing". Results land in [`results/`](results/) as Markdown, plus JSON with every
conflict and its label. After a scoring change, re-score a saved run without calling the API:
`python -m evals.run_eval --rescore evals/results/<file>.json`.

**Limits worth knowing.** Ten drafts is enough to catch regressions and compare models or prompts,
not to make claims about prose in general. The rulebook has 10 rules, so retrieval always includes
every rule and this set does not test retrieval quality. The drafts and annotations were written
by the same person (with an AI assistant), and the "unexpected" false positives are listed in each
results file because some may be fair catches the annotations missed.
