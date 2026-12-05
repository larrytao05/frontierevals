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
    scores = grade(record)
    out = {"trial_id": record["trial_id"], "variant": record["variant"], "policy": record["policy"],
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
