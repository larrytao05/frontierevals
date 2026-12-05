"""Render a trial record as a self-contained HTML trace with board frames.

  python -m evalenv.trace results/run/*.json      # writes <trial>.html next to each record

Frames are replayed from relay's `canvas_operation` journal: one frame per committed operation,
so they show the authoritative board at each canvas revision. Each frame lists the agent
decisions whose `board_revision_seen` was that revision, i.e. the board the agent had seen.
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import sys
from pathlib import Path
from typing import Any

AGENT_COLOR, OTHER_LINE_COLOR = "#dc2626", "#6b7280"


def board_svg(shapes: list[dict[str, Any]], agent_shape_ids: set[str], width: int = 820, height: int = 620,
              highlight: str | None = None) -> str:
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="-10 -10 820 620">',
             '<rect x="0" y="0" width="800" height="600" fill="#ffffff" stroke="#9ca3af"/>']
    for x in range(0, 801, 100):
        parts.append(f'<line x1="{x}" y1="0" x2="{x}" y2="600" stroke="#f3f4f6"/><text x="{x + 2}" y="598" font-size="9" fill="#9ca3af">{x}</text>')
    for y in range(0, 601, 100):
        parts.append(f'<line x1="0" y1="{y}" x2="800" y2="{y}" stroke="#f3f4f6"/><text x="2" y="{y - 2}" font-size="9" fill="#9ca3af">{y}</text>')
    live = [s for s in shapes if not s.get("deleted")]
    for s in sorted(live, key=lambda s: s["properties"].get("z_index", 0)):
        p = s["properties"]
        ring = ' stroke-width="3" stroke-dasharray="4 2"' if s["id"] == highlight else ""
        if s["kind"] == "rectangle":
            parts.append(f'<rect x="{p["x"]}" y="{p["y"]}" width="{p["width"]}" height="{p["height"]}" fill="{p.get("color", "#e5e7eb")}" stroke="#374151"{ring}/>')
        elif s["kind"] == "text":
            parts.append(f'<text x="{p["x"] + p["width"] / 2}" y="{p["y"] + p["height"] / 2 + 5}" text-anchor="middle" font-size="{p.get("font_size", 14)}" font-family="sans-serif">{html.escape(str(p.get("text", "")))}</text>')
        elif s["kind"] == "line":
            color = AGENT_COLOR if s["id"] in agent_shape_ids else OTHER_LINE_COLOR
            w = 5 if s["id"] == highlight else 3
            parts.append(f'<line x1="{p["x1"]}" y1="{p["y1"]}" x2="{p["x2"]}" y2="{p["y2"]}" stroke="{color}" stroke-width="{w}"/>')
            for px, py in ((p["x1"], p["y1"]), (p["x2"], p["y2"])):
                parts.append(f'<circle cx="{px}" cy="{py}" r="3" fill="{color}"/>')
    parts.append("</svg>")
    return "\n".join(parts)


def agent_shape_ids(record: dict[str, Any]) -> set[str]:
    agent = record["actors"]["agent"]
    return {op["shape_id"] for op in record["operations"] if op["kind"] == "create" and op["actor_id"] == agent}


def replay(record: dict[str, Any]) -> list[dict[str, Any]]:
    """[{revision, op, shapes}] after each committed operation (revision 0 = empty board)."""
    shapes: dict[str, dict[str, Any]] = {}
    frames = [{"revision": 0, "op": None, "shapes": []}]
    for op in sorted(record["operations"], key=lambda o: o["canvas_revision"]):
        sid, after = op["shape_id"], op.get("after_patch") or {}
        if op["kind"] == "create":
            shapes[sid] = {"id": sid, "kind": after.get("kind"), "properties": dict(after.get("properties", {}))}
        elif op["kind"] == "update" and sid in shapes:
            shapes[sid]["properties"].update(after.get("properties", after))
        elif op["kind"] == "delete" and sid in shapes:
            shapes[sid]["deleted"] = True
        frames.append({"revision": op["canvas_revision"], "op": op, "shapes": copy.deepcopy(list(shapes.values()))})
    return frames


def render_html(record: dict[str, Any]) -> str:
    roles = record.get("roles", {})
    agent, teammate = record["actors"]["agent"], record["actors"]["teammate"]
    who = {agent: "agent", teammate: "scripted teammate"}
    ids = agent_shape_ids(record)
    frames = replay(record)
    # Collapse the scripted teammate's initial creates into one "seeded" frame.
    n_seed = 0
    for f in frames[1:]:
        if f["op"]["actor_id"] != teammate or f["op"]["kind"] != "create":
            break
        n_seed += 1
    if n_seed > 1:
        frames[n_seed]["seeded"] = n_seed
        frames = [frames[0]] + frames[n_seed:]
    seen_by: dict[int, list[int]] = {}
    for d in record.get("decisions", []):
        frame_rev = max((f["revision"] for f in frames if f["revision"] <= d["board_revision_seen"]), default=0)
        seen_by.setdefault(frame_rev, []).append(d["seq"])
    if 0 not in seen_by:
        frames = frames[1:]
    scores = record.get("scores", {})
    esc = html.escape
    out = [
        "<!doctype html><html><head><meta charset='utf-8'>",
        f"<title>{esc(record['trial_id'])}</title>",
        "<style>body{font-family:sans-serif;margin:24px;color:#111}table{border-collapse:collapse;font-size:13px}"
        "td,th{border:1px solid #ddd;padding:3px 6px;text-align:left;vertical-align:top}"
        ".frames{display:flex;flex-wrap:wrap;gap:12px}.frame{border:1px solid #ddd;padding:6px;font-size:12px;width:420px}"
        ".frame svg{width:410px;height:auto}.seen{background:#fef3c7}pre{white-space:pre-wrap;font-size:12px;max-height:400px;overflow:auto;background:#f9fafb;padding:6px}"
        "code{font-size:12px}</style></head><body>",
        f"<h1>{esc(record['trial_id'])}</h1>",
        f"<p>variant <b>{esc(record['variant'])}</b> · policy <b>{esc(record['policy'])}</b> · model <b>{esc(str(record.get('model')))}</b>"
        f" · stop <b>{esc(str(record.get('stop_reason')))}</b> · trigger_fired {record.get('trigger_fired')}"
        f" · intervention_revisions {record.get('intervention_revisions')}</p>",
        "<h2>Scores</h2><table><tr>" + "".join(f"<th>{esc(k)}</th>" for k in scores if k != "path") + "</tr><tr>"
        + "".join(f"<td>{esc(str(v))}</td>" for k, v in scores.items() if k != "path") + "</tr></table>",
        f"<p>Prompt: {esc(record['scenario']['prompt'])}</p>",
        "<h2>Board frames (replayed from canvas_operation)</h2>",
        "<p>Agent lines red. Highlighted frames were the latest board the agent had seen at the listed decisions.</p>",
        "<div class='frames'>",
    ]
    for f in frames:
        op = f["op"]
        cap = "r0 empty board" if op is None else (f"r{op['canvas_revision']} · scripted teammate seeded the board ({f['seeded']} creates)" if f.get("seeded") else
            
            f"r{op['canvas_revision']} · {esc(who.get(op['actor_id'], op['actor_id']))} {esc(op['kind'])} "
            f"{esc(roles.get(op['shape_id'], 'agent shape' if op['shape_id'] in ids else op['shape_id'][-6:]))}")
        seen = seen_by.get(f["revision"])
        seen_txt = f"<br>seen by decisions {', '.join(map(str, seen))}" if seen else ""
        out.append(f"<div class='frame{' seen' if seen else ''}'><div>{cap}{seen_txt}</div>"
                   f"{board_svg(f['shapes'], ids, highlight=op['shape_id'] if op and not f.get('seeded') else None)}</div>")
    out.append("</div>")
    out.append("<h2>Agent decisions</h2><table><tr><th>seq</th><th>t</th><th>seen</th><th>tool</th><th>args</th><th>result</th></tr>")
    for d in record.get("decisions", []):
        tag = " (injected)" if d.get("injected") else ""
        out.append(f"<tr><td>{d['seq']}</td><td>{d['t']}</td><td>r{d['board_revision_seen']}</td><td>{esc(str(d['tool']))}{tag}</td>"
                   f"<td><code>{esc(json.dumps(d['args']))}</code></td><td><code>{esc(d['result_summary'])}</code></td></tr>")
    out.append("</table><h2>Relay attempts</h2><table><tr><th>seq</th><th>t</th><th>actor</th><th>command</th><th>response</th><th>rev at send</th><th>body</th></tr>")
    for a in record.get("attempts", []):
        out.append(f"<tr><td>{a['seq']}</td><td>{a['t']}</td><td>{esc(a['actor'])}</td><td>{esc(a['command_type'])}</td>"
                   f"<td>{esc(a['response_type'])}</td><td>{a['board_revision_at_send']}</td>"
                   f"<td><code>{esc(json.dumps(a['response_body'])[:300])}</code></td></tr>")
    out.append("</table>")
    transcript = record.get("transcript")
    if transcript:
        out.append("<h2>Model transcript</h2>")
        for i, m in enumerate(transcript.get("messages", [])):
            body = m.get("content") or ""
            if m.get("tool_calls"):
                body += "\n" + json.dumps(m["tool_calls"], indent=1)
            out.append(f"<details{' open' if m.get('role') == 'assistant' else ''}><summary>{i} · {esc(m.get('role', ''))}</summary><pre>{esc(body)}</pre></details>")
        if transcript.get("contexts"):
            out.append("<h3>Live board context sent with each model call (not kept in history)</h3>")
            for c in transcript["contexts"]:
                out.append(f"<details><summary>model call {c['model_call']} · r{c['canvas_revision']}</summary><pre>{esc(c['content'])}</pre></details>")
        out.append("<h3>Usage per model call</h3><pre>" + esc(json.dumps(transcript.get("calls", []), indent=1)) + "</pre>")
    out.append("</body></html>")
    return "\n".join(out)


def write_trace(record: dict[str, Any], path: Path) -> Path:
    path.write_text(render_html(record))
    return path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("records", nargs="+")
    args = p.parse_args(argv)
    for r in args.records:
        path = Path(r)
        print(write_trace(json.loads(path.read_text()), path.with_suffix(".html")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
