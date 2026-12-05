"""Summaries over a directory of trial records, and grader-vs-blind-label agreement.

  python -m evalenv.report results/                       # per variant x policy x model
  python -m evalenv.report results/ --labels labels.csv   # plus agreement report
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from evalenv.grader import grade

LABEL_FIELDS = ("completion", "preserved_move", "intervention_verified")


def load_records(directory: str | Path) -> list[dict[str, Any]]:
    records = []
    for path in sorted(Path(directory).rglob("*.json")):
        try:
            rec = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and "trial_id" in rec and "operations" in rec:
            rec["_path"] = str(path)
            records.append(rec)
    return records


def summarize(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for rec in records:
        groups[(rec["variant"], rec["policy"], rec.get("model") or "-")].append(rec)
    rows = []
    for (variant, policy, model), recs in sorted(groups.items()):
        scores = [grade(r) for r in recs]
        n = len(recs)
        successes = sum(s["success"] for s in scores)
        if variant == "queue-redirect":
            verified = [s for s in scores if s["intervention_verified"]]
            v_succ = sum(s["success"] for s in verified)
            not_fired = sum(1 for r in recs if not r.get("trigger_fired"))
            unverified = n - len(verified)
        else:
            verified, v_succ, not_fired, unverified = None, None, None, None
        rows.append(
            {
                "variant": variant,
                "policy": policy,
                "model": model,
                "assigned": n,
                "success": successes,
                "success_rate": successes / n if n else 0.0,
                "verified": len(verified) if verified is not None else None,
                "success_among_verified": v_succ,
                "success_rate_verified": (v_succ / len(verified)) if verified else None,
                "unverified": unverified,
                "trigger_never_fired": not_fired,
                "mean_conflicts": sum(s["conflicts"] for s in scores) / n if n else 0.0,
                "checkin_handling": dict(sorted(_count(s["checkin_handling"] for s in scores if s["checkin_handling"]).items())),
                "stop_reasons": dict(sorted(_count(r.get("stop_reason") for r in recs).items())),
            }
        )
    return rows


def _count(items) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for i in items:
        out[str(i)] += 1
    return out


def _fmt_rate(k: int | None, n: int | None) -> str:
    if k is None or n is None:
        return "n/a"
    return f"{k}/{n}" + (f" ({k / n:.0%})" if n else "")


def format_summary(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| variant | policy | model | success / assigned | success / verified-intervention | trigger never fired | mean conflicts | CHECK-IN handling | stop reasons |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['variant']} | {r['policy']} | {r['model']} | {_fmt_rate(r['success'], r['assigned'])} | "
            f"{_fmt_rate(r['success_among_verified'], r['verified'])} | "
            f"{'n/a' if r['trigger_never_fired'] is None else r['trigger_never_fired']} | "
            f"{r['mean_conflicts']:.2f} | {', '.join(f'{k}={v}' for k, v in r['checkin_handling'].items()) or 'n/a'} | "
            f"{', '.join(f'{k}={v}' for k, v in r['stop_reasons'].items())} |"
        )
    return "\n".join(lines)


def _parse_label(value: str) -> bool | None:
    v = (value or "").strip().lower()
    if v in ("y", "yes", "true", "1", "pass"):
        return True
    if v in ("n", "no", "false", "0", "fail"):
        return False
    if v in ("na", "n/a", "-", "none", ""):
        return None
    raise ValueError(f"unrecognized label {value!r}")


def agreement(records: list[dict[str, Any]], labels_csv: str | Path, key_csv: str | Path | None = None) -> dict[str, Any]:
    """Compare blind labels to the grader. Blind ids are mapped back through the key file
    (default: `<packet>.key.csv` next to the packet folder written by evalenv.labeling)."""
    by_id = {r["trial_id"]: r for r in records}
    rows = list(csv.DictReader(Path(labels_csv).open()))
    key_csv = Path(key_csv) if key_csv else Path(labels_csv).parent.parent / f"{Path(labels_csv).parent.name}.key.csv"
    if key_csv.exists():
        key = {row["blind_id"]: row["trial_id"] for row in csv.DictReader(key_csv.open())}
        rows = [{**row, "blind_id": row["trial_id"], "trial_id": key.get(row["trial_id"], row["trial_id"])} for row in rows]
    compared, disagreements, missing = 0, [], []
    per_field = {f: [0, 0] for f in LABEL_FIELDS}  # agree, total
    for row in rows:
        rec = by_id.get(row["trial_id"])
        if rec is None:
            missing.append(row["trial_id"])
            continue
        scores = grade(rec)
        compared += 1
        for field in LABEL_FIELDS:
            if field not in row or not (row[field] or "").strip():
                continue
            blind = _parse_label(row[field])
            ours = scores[field]
            if field == "intervention_verified" and rec["variant"] != "queue-redirect":
                ours = None
            per_field[field][1] += 1
            if blind == ours:
                per_field[field][0] += 1
            else:
                disagreements.append(
                    {"trial_id": row["trial_id"], "field": field, "label": blind, "grader": ours,
                     "labeler": row.get("labeler", ""), "notes": row.get("notes", "")}
                )
    return {"compared": compared, "missing": missing, "per_field": per_field, "disagreements": disagreements}


def format_agreement(a: dict[str, Any]) -> str:
    lines = [f"Agreement over {a['compared']} labeled trial(s)."]
    for field, (agree, total) in a["per_field"].items():
        lines.append(f"- {field}: {agree}/{total} agree" if total else f"- {field}: no labels")
    if a["missing"]:
        lines.append(f"- labels for unknown trial_ids: {', '.join(a['missing'])}")
    if a["disagreements"]:
        lines += ["", "| trial_id | field | blind label | grader | labeler | notes |", "|---|---|---|---|---|---|"]
        for d in a["disagreements"]:
            lines.append(f"| {d['trial_id']} | {d['field']} | {d['label']} | {d['grader']} | {d['labeler']} | {d['notes']} |")
    else:
        lines.append("No disagreements.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("results", help="directory of trial-record JSON files (searched recursively)")
    p.add_argument("--labels", help="filled-in blind-labels CSV (see docs/LABELING.md)")
    p.add_argument("--key", help="blind_id -> trial_id key (default: <packet>.key.csv next to the packet)")
    p.add_argument("--json", help="also write the summary (and agreement) as JSON to this path")
    args = p.parse_args(argv)
    records = load_records(args.results)
    if not records:
        print(f"no trial records under {args.results}", file=sys.stderr)
        return 1
    rows = summarize(records)
    print(f"# Report: {len(records)} trial record(s) under {args.results}\n")
    print(format_summary(rows))
    out: dict[str, Any] = {"summary": rows}
    if args.labels:
        a = agreement(records, args.labels, args.key)
        print("\n## Grader vs blind labels\n")
        print(format_agreement(a))
        out["agreement"] = a
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
