"""Run the continuity eval against a running ACCP stack.

    docker compose up -d
    python -m evals.run_eval --runs 3

Goes through the public API exactly as the SPA does (register, project, rules,
upload, wait for READY, analyze, poll), so it measures the whole pipeline:
ingestion, rule retrieval, the Gemini call, validation and the grounding
check. Each case is uploaded once and analysed --runs times; generation runs
at temperature 0.1, so runs differ a little and the spread is reported.

Writes evals/results/<date>-<model>.json (every conflict, labelled) and .md.
Costs one Gemini generation per case per run, plus embeddings at upload.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from evals.scoring import EVALS_DIR, load_dataset, score_case, spread, summarize_run

POLL_SECONDS = 2


class Api:
    def __init__(self, base_url: str) -> None:
        self.base = base_url.rstrip("/")
        self.token: str | None = None

    def _send(self, method: str, path: str, body: bytes | None, ctype: str | None) -> Any:
        headers = {"Accept": "application/json"}
        if ctype:
            headers["Content-Type"] = ctype
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.base + path, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            raise SystemExit(f"{method} {path} -> {exc.code}: {exc.read()[:300]!r}") from None
        return json.loads(raw) if raw else None

    def get(self, path: str) -> Any:
        return self._send("GET", path, None, None)

    def post_json(self, path: str, payload: dict[str, Any]) -> Any:
        return self._send("POST", path, json.dumps(payload).encode(), "application/json")

    def post_form(self, path: str, fields: dict[str, str]) -> Any:
        return self._send("POST", path, urllib.parse.urlencode(fields).encode(),
                          "application/x-www-form-urlencoded")

    def upload(self, fields: dict[str, str], filename: str, content: bytes) -> Any:
        boundary = uuid.uuid4().hex
        parts = [
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
            for k, v in fields.items()
        ]
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: text/plain\r\n\r\n".encode() + content + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        return self._send("POST", "/documents/upload", b"".join(parts),
                          f"multipart/form-data; boundary={boundary}")


def _wait(fetch, done, what: str, timeout: int) -> Any:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fetch()
        if done(value):
            return value
        time.sleep(POLL_SECONDS)
    raise SystemExit(f"Timed out after {timeout}s waiting for {what}")


def _model_label() -> str:
    env = Path(EVALS_DIR.parent, ".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_LLM_MODEL="):
                return line.split("=", 1)[1].strip()
    return "unknown-model"


def setup(api: Api, dataset: dict[str, Any]) -> tuple[str, dict[str, dict[str, str]]]:
    email = f"eval-{uuid.uuid4().hex[:10]}@example.com"
    password = secrets.token_urlsafe(18)
    api.post_json("/auth/register", {"email": email, "password": password, "display_name": "Eval"})
    api.token = api.post_form("/auth/token", {"username": email, "password": password})["access_token"]

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    project_id = api.post_json("/projects", {"name": f"Eval {stamp}",
                                             "description": "evals/run_eval.py"})["id"]
    for rule in dataset["rules"]:
        api.post_json(f"/projects/{project_id}/rules", rule)

    uploaded: dict[str, dict[str, str]] = {}
    for case in dataset["cases"]:
        up = api.upload({"project_id": project_id, "title": case["id"], "document_type": "LORE"},
                        f"{case['id']}.txt", case["text"].encode("utf-8"))
        history = _wait(lambda: api.get(f"/documents/{up['document_id']}/history"),
                        lambda h: h["versions"][0]["status"] in ("READY", "FAILED"),
                        f"ingestion of {case['id']}", timeout=180)
        if history["versions"][0]["status"] != "READY":
            raise SystemExit(f"Ingestion FAILED for {case['id']}")
        uploaded[case["id"]] = {"document_id": up["document_id"], "version_id": up["version_id"]}
        print(f"  ready   {case['id']}")
    return project_id, uploaded


def analyse(api: Api, project_id: str, ids: dict[str, str]) -> dict[str, Any]:
    started = time.monotonic()
    rid = api.post_json("/analyze", {"project_id": project_id, "analysis_mode": "FULL", **ids})["report_id"]
    result = _wait(lambda: api.get(f"/analyze/{rid}"),
                   lambda r: r["status"] in ("COMPLETE", "FAILED"), f"report {rid}", timeout=300)
    return {"report_id": rid, "status": result["status"],
            "seconds": round(time.monotonic() - started, 1),
            "report": result.get("report") or {}}


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.0%}"


def score_runs(dataset: dict[str, Any], runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Score every COMPLETE analysis; FAILED ones are listed, never scored."""
    cases = {c["id"]: c for c in dataset["cases"]}
    pooled = []
    for run in runs:
        scores = []
        for cid, res in run["cases"].items():
            if res["status"] != "COMPLETE":
                res.pop("score", None)
                continue
            score = score_case(cases[cid], res["conflicts"])
            res["score"] = {**score.__dict__}
            scores.append(score)
        run["summary"] = summarize_run(scores, dataset)
        pooled += scores
    seconds = sorted(r["seconds"] for run in runs for r in run["cases"].values()
                     if r["status"] == "COMPLETE")
    return {
        **summarize_run(pooled, dataset),
        "attempted": sum(len(run["cases"]) for run in runs),
        "failed": [
            {"run": i + 1, "case": cid, "status": r["status"]}
            for i, run in enumerate(runs) for cid, r in run["cases"].items()
            if r["status"] != "COMPLETE"
        ],
        "recall_per_run": spread([r["summary"]["recall"] for r in runs]),
        "median_seconds": seconds[len(seconds) // 2] if seconds else None,
    }


def render_markdown(out: dict[str, Any], dataset: dict[str, Any]) -> str:
    runs, agg = out["runs"], out["aggregate"]
    n = len(runs)
    rec = agg["recall_per_run"]
    per_run = ("" if rec["mean"] is None or rec["min"] == rec["max"]
               else f" (runs ranged {_pct(rec['min'])}–{_pct(rec['max'])})")
    lines = [
        f"# Eval results: {out['model']}, {out['date']}",
        "",
        f"{len(dataset['cases'])} drafts × {n} run(s) against a {len(dataset['rules'])}-rule rulebook. "
        f"**{agg['analyses']} of {agg['attempted']} analyses completed** and are scored below, pooled; "
        "failed analyses are listed at the end and not scored.",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Recall: right rule **and** right sentence | {_pct(agg['recall'])} "
        f"({agg['hits']} of {agg['expected']}){per_run} |",
        f"| Recall: right rule cited anywhere in the draft | {_pct(agg['rule_level_recall'])} |",
        f"| Precision | {_pct(agg['precision'])} ({agg['false_positives']} false positives: "
        f"{agg['fp_trap']} traps, {agg['fp_wrong_rule']} wrong rule, {agg['fp_unexpected']} unexpected) |",
        f"| Conflicts raised on clean drafts | {agg['clean_draft_conflicts']} "
        f"across {agg['clean_drafts_scored']} analyses |",
        f"| Quotes found verbatim in the draft (`passage_verified`) | {_pct(agg['grounded'])} "
        f"of {agg['conflicts']} conflicts |",
        f"| Median time, POST /analyze → COMPLETE | {agg['median_seconds']} s |",
        "",
        "## Per draft",
        "",
        "| Draft | Kind | Planted | Found (per completed analysis) | False positives |",
        "|---|---|---|---|---|",
    ]
    for case in dataset["cases"]:
        done = [r["cases"][case["id"]]["score"] for r in runs if "score" in r["cases"][case["id"]]]
        planted = ", ".join(e["rule_key"] for e in case["expected"]) or "none"
        if not done:
            found = "no completed analysis"
        elif case["expected"]:
            found = "; ".join(
                f"{e['rule_key']} {sum(e['rule_key'] in d['hits'] for d in done)}/{len(done)}"
                for e in case["expected"])
        else:
            found = "n/a"
        fps = sum(1 for d in done for c in d["labelled"]
                  if c["label"] in ("wrong_rule", "trap", "unexpected"))
        lines.append(f"| `{case['id']}` | {case['kind']} | {planted} | {found} | {fps} |")

    lines += ["", "## Every false positive, for review", ""]
    flagged = [(i + 1, cid, c) for i, r in enumerate(runs) for cid, res in r["cases"].items()
               if "score" in res for c in res["score"]["labelled"]
               if c["label"] in ("wrong_rule", "trap", "unexpected")]
    lines += [f"- run {k}, `{cid}`, **{c['label']}**: {c['rule_key']} ({c['severity']}), "
              f"quoting “{c['offending_passage']}”" for k, cid, c in flagged] or ["None."]

    lines += ["", "## Failed analyses (not scored)", ""]
    lines += [f"- run {f['run']}, `{f['case']}`: {f['status']}" for f in agg["failed"]] or ["None."]
    if out.get("notes"):
        lines += ["", "## Notes", "", out["notes"]]
    return "\n".join(lines) + "\n"


def write_results(out: dict[str, Any], dataset: dict[str, Any], stem: str) -> None:
    Path(stem + ".json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    md = render_markdown(out, dataset)
    Path(stem + ".md").write_text(md, encoding="utf-8")
    print("\n" + md)
    print(f"Wrote {stem}.json and .md")


def main() -> None:
    # Windows consoles default to cp1252, which cannot print the report's "→".
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://localhost:8000/api/v1")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--model-label", default=None,
                        help="Name for the results file; defaults to GEMINI_LLM_MODEL from .env")
    parser.add_argument("--rescore", metavar="RESULTS_JSON", default=None,
                        help="Re-score a saved results file (no API calls), e.g. after a scoring fix")
    args = parser.parse_args()
    dataset = load_dataset()

    if args.rescore:
        out = json.loads(Path(args.rescore).read_text(encoding="utf-8"))
        out["aggregate"] = score_runs(dataset, out["runs"])
        write_results(out, dataset, args.rescore.removesuffix(".json"))
        return

    api = Api(args.base_url)
    print("Setting up project, rules and drafts…")
    project_id, uploaded = setup(api, dataset)

    runs: list[dict[str, Any]] = []
    for run_no in range(1, args.runs + 1):
        run: dict[str, Any] = {"cases": {}}
        for case in dataset["cases"]:
            res = analyse(api, project_id, uploaded[case["id"]])
            run["cases"][case["id"]] = {
                "report_id": res["report_id"], "status": res["status"], "seconds": res["seconds"],
                "conflicts": res["report"].get("conflicts", []),
            }
            print(f"  run {run_no}  {case['id']:<32} {res['status']:<8} "
                  f"conflicts {len(run['cases'][case['id']]['conflicts'])}")
        runs.append(run)

    model = args.model_label or _model_label()
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = {"model": model, "date": date, "runs": runs}
    out["aggregate"] = score_runs(dataset, runs)
    (EVALS_DIR / "results").mkdir(exist_ok=True)
    # Not with_suffix(): model names contain dots ("gemini-2.5-flash-lite").
    write_results(out, dataset, str(EVALS_DIR / "results" / f"{date}-{model}"))


if __name__ == "__main__":
    sys.exit(main())
