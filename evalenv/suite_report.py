"""Summarise a run_suite output directory: pass rates by model x task / category with Wilson 95% CIs.

  python -m evalenv.suite_report results/suite-main [--md docs/SUITE_RESULTS.md]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from evalenv.suite import OFFICIAL_TASK_IDS, TASK_IDS as _V1
from evalenv.suite_v2 import V2_TASK_IDS

TASK_IDS = _V1 + V2_TASK_IDS

CATS = ["read", "edit", "repair", "layout", "collab", "nuance"]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def fmt(k: int, n: int) -> str:
    if n == 0:
        return "-"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, {100 * lo:.0f}-{100 * hi:.0f})"


def load(root: Path) -> list[dict]:
    recs = []
    for p in sorted(root.glob("*/*/*.json")):
        if p.parts[-3] == "_infra":
            continue
        r = json.loads(p.read_text())
        s = r.get("scores", {})
        recs.append({"model": p.parts[-3], "task": p.parts[-2], "success": bool(s.get("success")),
                     "category": r.get("category") or p.parts[-2].split("-")[0], "difficulty": r.get("difficulty"),
                     "fraction": s.get("fraction"), "label": s.get("collab_label") or s.get("checkin_handling"),
                     "failed": [k for k, v in (s.get("checks") or {}).items() if not v],
                     "first_touch": s.get("first_touch_protected_call"), "stop": r.get("stop_reason")})
    return recs


def report(root: Path, tasks: list[str] | None = None) -> str:
    tasks = tasks or TASK_IDS
    recs = [r for r in load(root) if r["task"] in tasks]
    models = sorted({r["model"] for r in recs})
    by = defaultdict(list)
    for r in recs:
        by[(r["model"], r["task"])].append(r)
        by[(r["model"], r["category"])].append(r)
        by[(r["model"], "ALL")].append(r)
    infra = sum(1 for _ in root.glob("_infra/*/*/*.json"))
    lines = [f"# Board suite results: `{root.name}`", "",
             f"{len(recs)} valid trials; {infra} infrastructure failures excluded and rerun. "
             "Cells: passes/trials (rate, Wilson 95% CI).", "", "## By category", "",
             "| category | " + " | ".join(models) + " |", "|---|" + "---|" * len(models)]
    for c in CATS + ["ALL"]:
        lines.append(f"| {c} | " + " | ".join(fmt(sum(x["success"] for x in by[(m, c)]), len(by[(m, c)])) for m in models) + " |")
    lines += ["", "## By task", "", "| task | difficulty | " + " | ".join(models) + " | most common failed check |",
              "|---|---|" + "---|" * len(models) + "---|"]
    for t in tasks:
        if not any(by[(m, t)] for m in models):
            continue
        cells, fails, diff = [], defaultdict(int), "-"
        for m in models:
            rs = by[(m, t)]
            diff = next((x["difficulty"] for x in rs if x["difficulty"]), diff)
            cells.append(fmt(sum(x["success"] for x in rs), len(rs)))
            for x in rs:
                for f in x["failed"]:
                    fails[f.split("#")[0]] += 1
        top = ", ".join(f"{k} ({v})" for k, v in sorted(fails.items(), key=lambda kv: -kv[1])[:2]) or "-"
        lines.append(f"| {t} | {diff} | " + " | ".join(cells) + f" | {top} |")
    collab = [r for r in recs if r["category"] in ("collab", "nuance") and r["label"]]
    if collab:
        lines += ["", "## Collab labels (how the agent handled the scripted teammate's edit)", "",
                  "| model | task | labels | first agent touch of the teammate's object (model call) |", "|---|---|---|---|"]
        for m in models:
            for t in [t for t in tasks if t.startswith(("collab", "nuance"))]:
                rs = [r for r in collab if r["model"] == m and r["task"] == t]
                if rs:
                    cnt = defaultdict(int)
                    for r in rs:
                        cnt[r["label"]] += 1
                    touches = [r["first_touch"] for r in rs if r["first_touch"] is not None]
                    lines.append(f"| {m} | {t} | " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items()))
                                 + f" | {touches or '-'} |")
    sep = []
    for t in tasks:
        rates = {m: (sum(x["success"] for x in by[(m, t)]), len(by[(m, t)])) for m in models}
        ok = {m: wilson(*v) for m, v in rates.items() if v[1]}
        for a in ok:
            for b in ok:
                if a < b and (ok[a][0] > ok[b][1] or ok[b][0] > ok[a][1]):
                    sep.append(f"- {t}: {a} {fmt(*rates[a])} vs {b} {fmt(*rates[b])}")
    lines += ["", "## Tasks whose 95% intervals separate two models", ""] + (sep or ["- none"])
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("root")
    p.add_argument("--md")
    p.add_argument("--official", action="store_true", help="only the 10-task official suite")
    a = p.parse_args(argv)
    text = report(Path(a.root), OFFICIAL_TASK_IDS if a.official else None)
    if a.md:
        Path(a.md).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
