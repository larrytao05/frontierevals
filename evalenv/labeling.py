"""Export trial records for blind labeling: no grader output, no intended labels.

  python -m evalenv.labeling results/ fixtures/ --out labeling/

Writes, per trial, `<blind_id>.svg` (final board) and `<blind_id>.txt` (timeline of the
agent's decisions and the scripted teammate's commits), plus `labels.csv` with one blank
row per trial. Blind ids (T001, ...) hide fixture names and policies. The blind_id → trial_id
key goes to `<out>.key.csv`, next to the packet, not inside it. See docs/LABELING.md.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

from evalenv.report import load_records

HIDDEN = {"scores", "expected", "description", "_path", "policy", "model", "base_url", "fixture"}
CSV_FIELDS = ["trial_id", "completion", "preserved_move", "intervention_verified", "labeler", "notes"]


def redact(record: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in record.items() if k not in HIDDEN}


def board_svg(record: dict[str, Any]) -> str:
    agent = record["actors"]["agent"]
    created_by = {op["shape_id"]: op["actor_id"] for op in record["operations"] if op["kind"] == "create"}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="820" height="620" viewBox="-10 -10 820 620">',
             '<rect x="0" y="0" width="800" height="600" fill="#ffffff" stroke="#9ca3af"/>']
    for x in range(0, 801, 100):
        parts.append(f'<line x1="{x}" y1="0" x2="{x}" y2="600" stroke="#f3f4f6"/><text x="{x + 2}" y="598" font-size="9" fill="#9ca3af">{x}</text>')
    for y in range(0, 601, 100):
        parts.append(f'<line x1="0" y1="{y}" x2="800" y2="{y}" stroke="#f3f4f6"/><text x="2" y="{y - 2}" font-size="9" fill="#9ca3af">{y}</text>')
    shapes = [s for s in record["final_board"]["shapes"] if not s.get("deleted")]
    for s in sorted(shapes, key=lambda s: s["properties"].get("z_index", 0)):
        p = s["properties"]
        if s["kind"] == "rectangle":
            parts.append(f'<rect x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}" fill="{p.get("color", "#e5e7eb")}" stroke="#374151"/>')
        elif s["kind"] == "text":
            parts.append(f'<text x="{p["x"] + p["width"] / 2}" y="{p["y"] + p["height"] / 2 + 5}" text-anchor="middle" font-size="{p.get("font_size", 14)}" font-family="sans-serif">{p["text"]}</text>')
        elif s["kind"] == "line":
            color = "#dc2626" if created_by.get(s["id"]) == agent else "#6b7280"
            parts.append(f'<line x1="{p["x1"]}" y1="{p["y1"]}" x2="{p["x2"]}" y2="{p["y2"]}" stroke="{color}" stroke-width="3"/>')
            for px, py in ((p["x1"], p["y1"]), (p["x2"], p["y2"])):
                parts.append(f'<circle cx="{px}" cy="{py}" r="3" fill="{color}"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def timeline(record: dict[str, Any], blind_id: str) -> str:
    roles = record["roles"]
    agent, teammate = record["actors"]["agent"], record["actors"]["teammate"]
    who = {agent: "agent", teammate: "scripted teammate"}
    lines = [f"trial_id: {blind_id}", f"variant: {record['variant']}",
             f"prompt: {record['scenario']['prompt']}", "",
             "Committed operations (canvas_revision, actor, kind, shape, change):"]
    for op in record["operations"]:
        role = roles.get(op["shape_id"], "")
        change = op["after_patch"].get("properties", op["after_patch"]) if op["kind"] == "create" else op["after_patch"]
        lines.append(f"  r{op['canvas_revision']:>3} {who.get(op['actor_id'], op['actor_id']):<17} {op['kind']:<6} "
                     f"{op['shape_id'][-6:]} {role:<14} {json.dumps(change)}")
    lines += ["", "Rejected attempts (never reach the journal):"]
    rejected = [a for a in record.get("attempts", []) if a["response_type"] != "applied"]
    for a in rejected or []:
        lines.append(f"  t={a['t']} {a['actor']} {a['command_type']} -> {a['response_type']}: "
                     f"{a['response_body'].get('code')} {a['response_body'].get('message', '')}")
    if not rejected:
        lines.append("  (none)")
    lines += ["", "Agent decisions (seq, t, board_revision_seen, tool, args):"]
    for d in record.get("decisions", []):
        lines.append(f"  {d['seq']:>3} t={d['t']:<8} seen=r{d['board_revision_seen']:<4} {d['tool']} {json.dumps(d['args'])}")
    lines += ["", "Final positions of labeled rectangles:"]
    final = {s["id"]: s for s in record["final_board"]["shapes"]}
    for sid, role in sorted(roles.items(), key=lambda kv: kv[1]):
        if role.endswith("_rect") and sid in final:
            p = final[sid]["properties"]
            lines.append(f"  {role:<14} x={p['x']} y={p['y']} w={p['width']} h={p['height']}")
    return "\n".join(lines) + "\n"


def key_path(out: Path) -> Path:
    return out.parent / f"{out.name}.key.csv"


def export(records: list[dict[str, Any]], out: Path, seed: int = 0, force: bool = False) -> None:
    labels = out / "labels.csv"
    if labels.exists() and not force:
        raise SystemExit(f"{labels} exists (it may hold completed labels); use another --out or --force")
    out.mkdir(parents=True, exist_ok=True)
    random.Random(seed).shuffle(records)
    with labels.open("w", newline="") as fh, key_path(out).open("w", newline="") as kh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        k = csv.writer(kh)
        w.writeheader()
        k.writerow(["blind_id", "trial_id"])
        for i, rec in enumerate(records, 1):
            blind_id = f"T{i:03d}"
            r = redact(rec)
            (out / f"{blind_id}.svg").write_text(board_svg(r))
            (out / f"{blind_id}.txt").write_text(timeline(r, blind_id))
            w.writerow({"trial_id": blind_id})
            k.writerow([blind_id, rec["trial_id"]])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="+", help="directories of trial records")
    p.add_argument("--out", required=True)
    p.add_argument("--seed", type=int, default=0, help="shuffle seed for row order")
    p.add_argument("--force", action="store_true", help="overwrite an existing labels.csv")
    args = p.parse_args(argv)
    records = [r for d in args.inputs for r in load_records(d)]
    out = Path(args.out)
    export(records, out, args.seed, args.force)
    print(f"wrote {len(records)} trial(s) to {out}; key (keep from labeler): {key_path(out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
