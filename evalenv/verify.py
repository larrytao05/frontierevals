"""Grade a trial-record file and write scores/reward files (used inside the Valkyrie task)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from evalenv.grader import grade


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trial")
    p.add_argument("--scores", help="write the full scores JSON here")
    p.add_argument("--reward", help="write {\"reward\": 0|1} here (Harbor/Valkyrie reward.json)")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args(argv)
    record = json.loads(Path(args.trial).read_text())
    if "variant" in record:
        scores = grade(record)
    else:
        from evalenv.suite import load_task
        from evalenv.suite_grader import grade_task
        r, task = record, load_task(record["task_id"])
        acted = bool(r.get("teammate_actions")) if task.get("teammate") else None
        scores = grade_task(task, r["final_board"]["shapes"], r["roles"], r.get("answer"),
                            r.get("asks") or [], teammate_acted=acted,
                            agent_writes=len(r.get("writes") or []))
    out = {"trial_id": record["trial_id"], "variant": record.get("variant") or record.get("task_id"),
           "policy": record["policy"],
           "model": record.get("model"), "stop_reason": record.get("stop_reason"), **scores}
    if args.scores:
        Path(args.scores).write_text(json.dumps(out, indent=2))
    if args.reward:
        Path(args.reward).write_text(json.dumps({"reward": 1 if scores["success"] else 0}))
    if not args.quiet:
        print(json.dumps({k: v for k, v in out.items() if k != "path"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
