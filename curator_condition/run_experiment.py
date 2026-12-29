"""Run the curator-matched condition on every experiment pair and summarise the run.

The pair list (experiment_pair_ids.json) holds every pair_uid in
software-id-resolution/consolidated/final_labels.csv, in file order. Labels are not
needed to run; join them at analysis time.

The output folder gets one JSON per pair (pair_NNNN.json), plus:
  manifest.json       configuration fingerprint, and one entry per start of the run
  page_failures.csv   every link the agent opened but could not read as the curator saw it
  run_summary.json    counts of verdicts, unfinished pairs, page failures and usage
"""
import argparse
import asyncio
import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import criteria
import run
from src.curation_agent.config import LLM_MODEL

HERE = Path(__file__).parent
REPO = HERE.parent
# Code that decides what the agent sees. Hashed because curator_condition/ is not tracked by git.
CODE_FILES = [HERE / "run.py", HERE / "public_proxy.py", REPO / "src/curation_agent/retrieval/adapters.py",
              REPO / "src/curation_agent/retrieval/http.py", REPO / "src/curation_agent/retrieval/web.py",
              REPO / "src/curation_agent/agent.py", REPO / "src/curation_agent/models.py"]


def use_criteria_prompt():
    """Switch run.py to the prompt with the curators' criteria, leaving the original condition unchanged."""
    original = run.agent_instructions()
    if not original.startswith(run.INSTRUCTIONS):
        raise ValueError("run.agent_instructions() no longer starts with INSTRUCTIONS")
    instructions = criteria.INSTRUCTIONS + original[len(run.INSTRUCTIONS):]
    run.agent_instructions = lambda: instructions
    run.CurationOutput = criteria.CriteriaOutput
    run.CONDITION = criteria.CONDITION
    CODE_FILES.append(HERE / "criteria.py")


def sha256(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def fingerprint(ids, panels_path):
    return {
        "condition": run.CONDITION,
        "model": LLM_MODEL,
        "request_limit": run.REQUEST_LIMIT,
        "tool_calls_limit": run.TOOL_CALLS_LIMIT,
        "instructions_sha256": sha256(run.agent_instructions()),
        "pair_ids_sha256": sha256(json.dumps(ids)),
        "pairs": len(ids),
        "panels_sha256": sha256(panels_path.read_bytes()),
        "code_sha256": {str(f.relative_to(REPO)): sha256(f.read_bytes()) for f in CODE_FILES},
    }


def check_manifest(output, current, force):
    path = output / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else {"fingerprint": current, "runs": []}
    changed = sorted(k for k in current if manifest["fingerprint"].get(k) != current[k])
    if changed and not force:
        sys.exit(f"{path}: configuration differs from the earlier run in {', '.join(changed)}. "
                 "Use a new --output, or --force to continue and record the change.")
    manifest["runs"].append({
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_commit": git("rev-parse", "HEAD"),
        "git_dirty": bool(git("status", "--porcelain")),
        "changed": changed,
        "fingerprint": current if changed else None,
    })
    run.write_json(path, manifest)


def summarise(output, ids):
    width = max(2, len(str(len(ids))))
    decisions, confidence, applied = Counter(), Counter(), Counter()
    mismatches = []
    served, problems, hosts = Counter(), Counter(), Counter()
    rows, unfinished = [], []
    totals = Counter()
    for i, uid in enumerate(ids, 1):
        name = f"pair_{i:0{width}}.json"
        for status, path in (("result", output / name), ("budget_exhausted", output / "budget_exhausted" / name)):
            if path.exists():
                break
        else:
            unfinished.append(uid)
            continue
        data = json.loads(path.read_text())
        if status == "result":
            decisions[data["decision"]] += 1
            confidence[data["confidence"]] += 1
            if "criterion" in data:
                applied[str(data["criterion"] or "none")] += 1
                if criteria.criterion_mismatch(data):
                    mismatches.append(uid)
        else:
            decisions["budget_exhausted"] += 1
        pages = data.get("pages", [])
        totals["pages_opened"] += len(pages)
        totals["rejected_links"] += len(data.get("rejected_links", []))
        totals["seconds"] += data.get("seconds") or 0
        for key, value in (data.get("usage") or {}).items():
            totals[key] += value or 0
        for page in pages:
            served[page["served"] or "none"] += 1
            if page["served"] == "page":
                continue
            totals["page_failures"] += 1
            hosts[urlsplit(page["url"]).hostname or ""] += 1
            for problem in page["problems"]:
                problems[problem.split(":")[0]] += 1
            rows.append({"pair_id": uid, "file": str(path.relative_to(output)), "pair_status": status,
                         "url": page["url"], "final": page["final"], "http_status": page["status"],
                         "served": page["served"], "plain_http": page["plain_http"],
                         "problems": "; ".join(page["problems"])})
    with (output / "page_failures.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["pair_id", "file", "pair_status", "url", "final", "http_status",
                                               "served", "plain_http", "problems"])
        writer.writeheader()
        writer.writerows(rows)
    failures_log = output / "model_failures.jsonl"
    errors_log = output / "pair_errors.jsonl"
    summary = {
        "pairs": len(ids),
        "finished": len(ids) - len(unfinished),
        "unfinished": len(unfinished),
        "decisions": dict(decisions),
        "confidence": dict(confidence),
        "model_failures_logged": len(failures_log.read_text().splitlines()) if failures_log.exists() else 0,
        "pair_errors_logged": len(errors_log.read_text().splitlines()) if errors_log.exists() else 0,
        "pages_opened": totals["pages_opened"],
        "page_failures": totals["page_failures"],
        "pages_served": dict(served),
        "page_problems": dict(problems.most_common()),
        "page_failure_hosts_top20": dict(hosts.most_common(20)),
        "rejected_links": totals["rejected_links"],
        "usage": {k: totals[k] for k in ("requests", "tool_calls", "input_tokens", "output_tokens")},
        "hours": round(totals["seconds"] / 3600, 2),
    }
    if applied:
        summary["criteria"] = dict(sorted(applied.items()))
        summary["criterion_verdict_mismatches"] = mismatches
    run.write_json(output / "run_summary.json", summary)
    return summary


async def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ids", type=Path, default=HERE / "experiment_pair_ids.json")
    parser.add_argument("--panels", type=Path, default=HERE / "panels.json")
    parser.add_argument("--prompt", choices=["original", "criteria"], default="original",
                        help="criteria: the prompt with the human curators' criteria (criteria.py)")
    parser.add_argument("--output", type=Path, help="Default: results/experiment/<condition>")
    parser.add_argument("--concurrency", type=int, default=1, help="Pairs run at once (default 1)")
    parser.add_argument("--limit", type=int, help="Run only the first N pairs, for a quick check")
    parser.add_argument("--force", action="store_true", help="Continue even if the configuration changed")
    parser.add_argument("--summarize-only", action="store_true", help="Rewrite the summary files without running")
    args = parser.parse_args()
    if args.prompt == "criteria":
        use_criteria_prompt()
    args.output = args.output or REPO / "results/experiment" / run.CONDITION
    ids = json.loads(args.ids.read_text())
    panels = json.loads(args.panels.read_text())
    if missing := [uid for uid in ids if uid not in panels]:
        parser.error(f"{len(missing)} pair IDs have no panel, e.g. {missing[0]}")
    if not args.summarize_only:
        args.output.mkdir(parents=True, exist_ok=True)
        check_manifest(args.output, fingerprint(ids, args.panels), args.force)
        # --limit keeps the full list's numbering, so a later full run resumes the same files.
        await run.run_pairs(ids, panels, args.output, condition=run.CONDITION,
                            concurrency=args.concurrency, limit=args.limit)
    summary = summarise(args.output, ids)
    print(json.dumps({k: summary[k] for k in ("finished", "unfinished", "decisions", "pages_opened",
                                              "page_failures", "page_problems")}, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
