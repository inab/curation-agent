#!/usr/bin/env python3
"""
Freeze the inputs of the agent vs. human analysis in analysis/input/.

This is the only script that reads the annotation repository (software-id-resolution) and the raw
agent results. Everything after it runs from the snapshot. Annotators are coded A01..A16 exactly as
in the annotation paper; names and notes are never written.

    uv run --group analysis python analysis/build_inputs.py --labels-repo ../labelstudio/software-id-resolution
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
RUNS = {"criteria": "curator_matched_v2_criteria", "original": "curator_matched_v2"}
# Same correction as NAME_FIXUP in software-id-resolution/generate_round2_tasks.py.
NAME_FIXUP = {"AINA JENE": "RUBÉN CORDERO", "AINA JENNE": "RUBÉN CORDERO"}


def read(path):
    return pd.read_csv(path, keep_default_na=False)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def git_commit(repo):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()


# has_link and is_galaxy follow software-id-resolution/analysis/paper_analysis.py.
def has_link(data):
    return bool(data.get("repository") or data.get("webpage"))


def is_galaxy(data):
    return any(s.startswith("galaxy") or s == "toolshed" for s in data.get("source") or [])


def record_based(row):
    """Screening flags that come from the records, not from annotators' notes (as in the annotation paper)."""
    kinds = set(row["signals"].split(";")) - {"raised_earlier"}
    if "text_mention" in kinds and "description of" not in row["evidence"]:
        kinds.discard("text_mention")
    return bool(kinds)


def normalise_url(url):
    """Host without www, plus path without a trailing slash or .git; scheme, query and fragment are dropped."""
    url = str(url).strip().lower()
    parts = urlsplit(url if "://" in url else "http://" + url)
    host = (parts.hostname or "").removeprefix("www.")
    return host + parts.path.rstrip("/").removesuffix(".git") if host else ""


def urls(data):
    found = []
    for field in ("webpage", "download", "source_code", "links", "repository", "documentation"):
        for value in data.get(field) or []:
            found.append(value.get("url") if isinstance(value, dict) else value)
    return {n for u in found if u and (n := normalise_url(u))}


def agent_rows(run, folder, ids):
    for i, uid in enumerate(ids, 1):
        name = f"pair_{i:04d}.json"
        paths = [p for p in (folder / name, folder / "budget_exhausted" / name) if p.exists()]
        if len(paths) != 1:
            sys.exit(f"{folder}/{name}: expected one result, found {len(paths)}")
        d = json.loads(paths[0].read_text())
        if d["pair_id"] != uid:
            sys.exit(f"{paths[0]}: holds {d['pair_id']}, expected {uid}")
        pages, usage = d.get("pages") or [], d.get("usage") or {}
        yield {"pair_uid": uid, "run": run,
               "verdict": d["decision"].capitalize() if "decision" in d else "No verdict",
               "confidence": (d.get("confidence") or "").capitalize(), "criterion": d.get("criterion") or "",
               "pages_opened": len(pages), "pages_failed": sum(p["served"] != "page" for p in pages),
               "tokens": (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0) if usage else "",
               "seconds": d.get("seconds")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--labels-repo", type=Path, default=REPO.parent / "labelstudio/software-id-resolution")
    parser.add_argument("--results", type=Path, default=REPO / "results/experiment")
    parser.add_argument("--output", type=Path, default=HERE / "input")
    args = parser.parse_args()
    src = {
        "final": args.labels_repo / "consolidated_final/annotators_only/final_labels.csv",
        "before_round3": args.labels_repo / "consolidated/final_labels.csv",
        "round1": args.labels_repo / "rounds/round_1/analysis/annotations_long.csv",
        "round2": args.labels_repo / "rounds/round_2/analysis/annotations_long.csv",
        "round3": args.labels_repo / "rounds/round_3/analysis/annotations_long.csv",
        "screening": args.labels_repo / "data/rule_screening.csv",
        "records": args.labels_repo / "data/enriched_pairs.14052026.json",
        "reviewed": args.labels_repo / "data/manual_adjudications.json",
        "blocklist": args.labels_repo / "data/pairs_to_ignore_bug.json",
        "pair_ids": REPO / "curator_condition/experiment_pair_ids.json",
        "tuning_ids": REPO / "curator_condition/pilot_pair_ids.json",
    }
    ids = json.loads(src["pair_ids"].read_text())
    tuning = set(json.loads(src["tuning_ids"].read_text()))
    final = read(src["final"]).set_index("pair_uid")
    before = read(src["before_round3"]).set_index("pair_uid")
    if set(ids) != set(final.index) or set(ids) != set(before.index) or len(set(ids)) != len(ids):
        sys.exit("The experiment pairs and the labelled pairs differ")
    if len(tuning) != 16 or not tuning <= set(ids):
        sys.exit("Unexpected tuning pairs")

    # Names from rounds 1 to 3 after the blocklist, sorted: the coding of the annotation paper.
    drop = {e["pair_key"] for e in json.loads(src["blocklist"].read_text())["ignore_definitely"]}
    rounds = {}
    for i in (1, 2, 3):
        d = read(src[f"round{i}"])
        rounds[i] = d[~d["pair_uid"].isin(drop)].assign(annotator=lambda x: x["annotator"].replace(NAME_FIXUP))
    names = sorted(set().union(*(set(d["annotator"]) for d in rounds.values())))
    code = {n: f"A{i:02d}" for i, n in enumerate(names, 1)}
    r3 = rounds[3]
    if (r3.groupby("pair_uid")["annotator"].nunique() != 3).any() or r3.duplicated(["pair_uid", "annotator"]).any():
        sys.exit("Every round 3 pair needs exactly three annotators")
    r3 = r3.assign(annotator=r3["annotator"].map(code)).sort_values(["pair_uid", "annotator"])

    screen = read(src["screening"])
    flagged = set(screen.loc[screen.apply(record_based, axis=1), "pair_uid"])
    # Pairs the study lead reviewed on 23 Dec, when the rule on rewrites was written down.
    reviewed = {a["pair_uid"] for a in json.loads(src["reviewed"].read_text())["adjudications"]}
    records = json.loads(src["records"].read_text())
    rows = []
    for uid in ids:
        a, b = (x.get("data", x) for x in records[uid])
        rows.append({
            "pair_uid": uid, "conflict_id": final.at[uid, "conflict_id"], "tuning": uid in tuning,
            "final_label": final.at[uid, "final_label"], "resolution": final.at[uid, "resolution"],
            "label_before_round3": before.at[uid, "final_label"],
            "ignore_bucket": final.at[uid, "ignore_bucket"],
            "missing_link": not (has_link(a) and has_link(b)), "galaxy": is_galaxy(a) or is_galaxy(b),
            "flagged": uid in flagged, "reviewed": uid in reviewed,
            "shared_url_baseline": "Same" if urls(a) & urls(b) else "Different"})
    verdicts = [r for run, folder in RUNS.items() for r in agent_rows(run, args.results / folder, ids)]

    args.output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(args.output / "pairs.csv", index=False)
    r3[["pair_uid", "annotator", "label", "confidence"]].to_csv(args.output / "round3_labels.csv", index=False)
    pd.DataFrame(verdicts).to_csv(args.output / "agent_verdicts.csv", index=False)

    digest = {}
    for folder in RUNS.values():
        h = hashlib.sha256()
        for p in sorted((args.results / folder).rglob("pair_*.json")):
            h.update(p.name.encode() + p.read_bytes())
        digest[folder] = {"verdict_files_sha256": h.hexdigest(),
                          "manifest_sha256": sha256(args.results / folder / "manifest.json")}
    provenance = {"labels_repo_commit": git_commit(args.labels_repo), "agent_repo_commit": git_commit(REPO),
                  "sources": {k: {"file": p.name, "sha256": sha256(p)} for k, p in src.items()},
                  "agent_runs": digest}
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=1) + "\n")

    text = "".join(p.read_text() for p in args.output.iterdir() if p.suffix in (".csv", ".json")).lower()
    # Labels that are already coded (A01 to A16) map to themselves and are not names.
    if any(n.lower() in text for n in names if n != code[n]):
        for p in args.output.glob("*.csv"):
            p.unlink()
        sys.exit("An annotator name leaked into the snapshot; the CSV files were deleted")
    print(f"{len(rows)} pairs, {len(r3)} round 3 labels, {len(verdicts)} verdicts -> {args.output}")


if __name__ == "__main__":
    main()
