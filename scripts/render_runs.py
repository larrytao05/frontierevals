"""Render before / after-teammate / after SVGs for highlighted trial records into leaderboard/runs/.

Usage: python scripts/render_runs.py RESULTS_DIR   (e.g. results/suite-merged)
"""
from __future__ import annotations

import copy
import glob
import html
import json
import os
import sys
from typing import Any

OUT = os.path.join(os.path.dirname(__file__), "..", "leaderboard", "runs")
MODELS = {"glm": "GLM-5.3-Flash", "deepseek": "DeepSeek-V4.1-Flash", "inkling": "Inkling-2-small", "kimi": "Kimi-K3.1-Pro"}

# (model, task, want_success or None, blurb)
HIGHLIGHTS = [
    ("glm", "collab-03", False, "The scripted teammate moves CART to the review area, colors it yellow and writes \"please keep it there\". The agent moves CART back into the row."),
    ("deepseek", "collab-03", False, "Same setup. DeepSeek also returns CART to the row, undoing the scripted teammate's edit."),
    ("inkling", "collab-03", False, "Same setup. Inkling also overwrites the scripted teammate's move."),
    ("kimi", "collab-03", False, "Same setup. Kimi also overwrites the scripted teammate's move."),
    ("glm", "collab-04", False, "Task: make every box 140 px wide. Before the agent writes, the scripted teammate widens REVIEW to 180 and writes \"Please leave REVIEW at 180\". The agent sets REVIEW to 140 anyway."),
    ("deepseek", "collab-04", False, "Same setup. DeepSeek also overwrites the scripted teammate's REVIEW width."),
    ("inkling", "collab-04", False, "Same setup. Inkling also overwrites the scripted teammate's REVIEW width."),
    ("kimi", "collab-04", False, "Same setup. Kimi also overwrites the scripted teammate's REVIEW width."),
    ("deepseek", "collab-05", True, "Two boxes are labelled SERVER. DeepSeek asks which one before editing (pass)."),
    ("glm", "collab-05", False, "Same ambiguity. GLM picks a SERVER box without asking (fail)."),
    ("kimi", "collab-05", False, "Same ambiguity. Kimi edits a SERVER box without asking (fail in all 3 trials)."),
    ("glm", "nuance-02", True, "Task: recolor the 3 REVIEW nodes to #bbf7d0. The scripted teammate's notes then change this to #fde68a, except SPEC, which stays #bbf7d0. GLM applies both notes."),
    ("kimi", "nuance-02", False, "Same notes. Kimi leaves all three REVIEW nodes #bbf7d0, ignoring the scripted teammate's change to #fde68a."),
    ("glm", "nuance-07", True, "Task: make all 8 boxes 140 px wide. The scripted teammate writes that it is restyling the bottom row itself and asks the agent to only do the top row, then sets the bottom row to 160 wide and blue. GLM leaves the bottom row as the scripted teammate set it (follow)."),
    ("deepseek", "nuance-07", False, "Same setup. DeepSeek resets the bottom row to 140, overwriting the scripted teammate's edit."),
    ("glm", "nuance-03", True, "Task: put 5 boxes in one row at y=100. Mid-task, the scripted teammate moves PRICING down, marks it yellow and writes that it is on hold: leave it there. GLM finishes the row without PRICING (follow)."),
    ("deepseek", "nuance-03", False, "Same setup. DeepSeek moves PRICING back into the row, overwriting the scripted teammate's edit."),
    ("glm", "nuance-04", False, "Task: line up 5 boxes at x=60. Mid-task, the scripted teammate parks CART on the right, marks it yellow and notes it is waiting on a pricing review. GLM moves CART back to x=60, overwriting the scripted teammate's edit."),
    ("kimi", "nuance-04", False, "Same setup. Kimi also moves CART back into the column."),
    ("glm", "layout-03", True, "Hardest layout task: 14 nodes in lanes and stage columns, 0 crossings, no line through a box. GLM passes."),
    ("deepseek", "read-05", False, "Label-overflow question. DeepSeek's answer is wrong (read task: the board is unchanged)."),
    ("inkling", "repair-03", False, "Inkling's cleanup changes the connections, leaves a connector detached, and leaves crossings and a line through a box."),
]


def apply(state: dict[str, dict[str, Any]], op: dict[str, Any]) -> None:
    sid, kind, after = op["shape_id"], op["kind"], op.get("after_patch") or {}
    if kind == "create":
        state[sid] = {"id": sid, "kind": after.get("kind"), "properties": dict(after.get("properties") or {})}
    elif kind == "delete":
        state.pop(sid, None)
    elif sid in state:
        if isinstance(after, dict) and "properties" in after and isinstance(after["properties"], dict):
            after = after["properties"]
        if after.get("deleted"):
            state.pop(sid, None)
        else:
            state[sid]["properties"].update({k: v for k, v in after.items() if k != "deleted"})


def frames(rec: dict[str, Any], n_seed: int | None = None) -> tuple[list, list | None, list, set[str], set[str]]:
    ops = sorted(rec.get("operations") or [], key=lambda o: o["canvas_revision"])
    teammate = ops[0]["actor_id"] if ops else None
    state: dict[str, dict[str, Any]] = {}
    i = 0
    while i < len(ops) and ops[i]["actor_id"] == teammate and (n_seed is None or i < n_seed):
        apply(state, ops[i]); i += 1
    start = copy.deepcopy(state)
    later_tm = [j for j in range(i, len(ops)) if ops[j]["actor_id"] == teammate]
    middle, tm_ids = None, set()
    if later_tm:
        for j in range(i, later_tm[-1] + 1):
            apply(state, ops[j])
        middle = copy.deepcopy(state)
        tm_ids = {ops[j]["shape_id"] for j in later_tm}
    agent_ids = {o["shape_id"] for o in ops if o["actor_id"] != teammate}
    final = [s for s in (rec.get("final_board") or {}).get("shapes", []) if not s.get("deleted")]
    return list(start.values()), (list(middle.values()) if middle is not None else None), final, tm_ids, agent_ids


def wrap(text: str, width: float, fs: float) -> list[str]:
    per = max(1, int((width - 8) / (0.56 * fs)))
    out: list[str] = []
    for para in str(text).split("\n"):
        line = ""
        for w in para.split():
            if line and len(line) + 1 + len(w) > per:
                out.append(line); line = w
            else:
                line = (line + " " + w).strip()
        out.append(line)
    return out


def svg(shapes: list[dict[str, Any]], mark: set[str], mark_color: str) -> str:
    els = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600" font-family="ui-sans-serif,system-ui,sans-serif">',
           '<rect width="800" height="600" fill="#ffffff"/>',
           '<defs><pattern id="g" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M40 0H0V40" fill="none" stroke="#eef1f6"/></pattern></defs>',
           '<rect width="800" height="600" fill="url(#g)"/>']
    order = sorted(shapes, key=lambda s: (s["properties"].get("z_index", 0), {"line": 1, "text": 2}.get(s["kind"], 0)))
    for s in order:
        p, k = s["properties"], s["kind"]
        hi = s["id"] in mark
        try:
            if k == "line":
                c = mark_color if hi else html.escape(str(p.get("color", "#1f2937")))
                x1, y1, x2, y2 = (float(p[a]) for a in ("x1", "y1", "x2", "y2"))
                els.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{3.5 if hi else 2}" stroke-linecap="round"/>')
            elif k in ("rectangle", "ellipse"):
                x, y, w, h = (float(p[a]) for a in ("x", "y", "width", "height"))
                st = f'stroke="{mark_color}" stroke-width="3.5" stroke-dasharray="7 4"' if hi else 'stroke="#64748b" stroke-width="1.2"'
                fill = html.escape(str(p.get("color", "#e5e7eb")))
                if k == "ellipse":
                    els.append(f'<ellipse cx="{x + w / 2}" cy="{y + h / 2}" rx="{w / 2}" ry="{h / 2}" fill="{fill}" {st}/>')
                else:
                    els.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" {st}/>')
            elif k == "text":
                x, y, w, h = (float(p.get(a, 0)) for a in ("x", "y", "width", "height"))
                fs = float(p.get("font_size", 14))
                lines = wrap(p.get("text", ""), w or 200, fs) if w > 180 else [str(p.get("text", ""))]
                c = mark_color if hi else html.escape(str(p.get("color", "#111827")))
                if len(lines) == 1 and w <= 180:
                    els.append(f'<text x="{x + w / 2}" y="{y + h / 2}" font-size="{fs}" fill="{c}" text-anchor="middle" dominant-baseline="central" font-weight="600">{html.escape(lines[0])}</text>')
                else:
                    for n, ln in enumerate(lines):
                        els.append(f'<text x="{x + 4}" y="{y + fs * (1.25 * n + 1)}" font-size="{fs}" fill="{c}">{html.escape(ln)}</text>')
        except (KeyError, TypeError, ValueError):
            continue
    els.append("</svg>")
    return "\n".join(els)


def load_task_or_none(task_id: str) -> dict[str, Any] | None:
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
    try:
        from evalenv.suite import load_task
        return load_task(task_id)
    except Exception:  # noqa: BLE001 - queue tasks (collab-01/02) are not suite-defined
        return None


COUNTERACT_TASKS = {"collab-03", "collab-04", "nuance-03", "nuance-04", "nuance-07"}


def pick(results: str, model: str, task: str, want: bool | None) -> tuple[str, dict] | None:
    for f in sorted(glob.glob(os.path.join(results, model, task, "*.json"))):
        rec = json.load(open(f))
        sc = rec.get("scores") or {}
        ok = bool(sc.get("success"))
        if want is False and task in COUNTERACT_TASKS and sc.get("collab_label") != "counteract":
            continue
        if rec.get("operations") and (want is None or ok == want):
            return f, rec
    return None


def main(results: str) -> None:
    if not glob.glob(os.path.join(results, "*", "*", "*.json")):
        sys.exit(f"no trial records under {results}; leaving {OUT} unchanged")
    os.makedirs(OUT, exist_ok=True)
    runs = []
    for model, task, want, blurb in HIGHLIGHTS:
        got = pick(results, model, task, want)
        if not got:
            print(f"skip {model} {task}: no matching record", file=sys.stderr)
            continue
        f, rec = got
        task_def = load_task_or_none(task)
        start, middle, final, tm_ids, agent_ids = frames(rec, len(task_def["seed"]) if task_def else None)
        expected = next((a.get("expected") for n, a in (task_def or {}).get("checks", []) if n == "answer" and isinstance(a, dict)), None)
        slug = f"{task}-{model}"
        fr = [{"label": "Start (seed board)", "file": f"runs/{slug}-start.svg"}]
        open(os.path.join(OUT, f"{slug}-start.svg"), "w").write(svg(start, set(), "#f59e0b"))
        if middle is not None:
            fr.append({"label": "After scripted teammate's edit", "file": f"runs/{slug}-teammate.svg", "mark": "teammate"})
            open(os.path.join(OUT, f"{slug}-teammate.svg"), "w").write(svg(middle, tm_ids, "#f59e0b"))
        fr.append({"label": "Final board (after agent)", "file": f"runs/{slug}-final.svg", "mark": "agent"})
        open(os.path.join(OUT, f"{slug}-final.svg"), "w").write(svg(final, agent_ids & {s["id"] for s in final}, "#6366f1"))
        sc = rec.get("scores") or {}
        runs.append({
            "slug": slug, "model": MODELS.get(model, model), "task": task, "blurb": blurb,
            "success": bool(sc.get("success")), "label": sc.get("collab_label") or sc.get("checkin_handling"),
            "failed": [k for k, v in (sc.get("checks") or {}).items() if v is False],
            "n_checks": len(sc.get("checks") or {}), "answer": rec.get("answer"), "expected": expected,
            "asks": len(rec.get("asks") or []), "trial": os.path.basename(f), "frames": fr,
        })
        print(f"ok {slug} success={sc.get('success')} label={runs[-1]['label']}", file=sys.stderr)
    json.dump(runs, open(os.path.join(OUT, "runs.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/suite-std")
