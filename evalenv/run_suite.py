"""Run a model x task x trial matrix of board-suite trials (resumable).

  python -m evalenv.run_suite --models glm deepseek --tasks all --trials 5 --out results/suite-main
Each trial is a subprocess of evalenv.run_task; results land in <out>/<model>/<task>/<trial>.json.
Existing valid trials count toward --trials; infrastructure failures (HTTP 401/429, endpoint
errors, timeouts before the first model reply) are moved to <out>/_infra/ and rerun.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
from pathlib import Path

from evalenv.suite import OFFICIAL_TASK_IDS, TASK_IDS
from evalenv.suite_v2 import V2_TASK_IDS

MODELS = {
    "glm": ("nvidia/GLM-5.3-Flash-NVFP4", "https://team-94--ep-glm-5-3-flash-nvfp4-server.us-west.modal.direct/v1"),
    "deepseek": ("deepseek-ai/DeepSeek-V4.1-Flash-1017",
                 "https://team-94--ep-deepseek-v4-1-flash-1017-server.us-west.modal.direct/v1"),
    "kimi": ("moonshotai/Kimi-K3.1-Pro", "https://team-94--ep-kimi-k3-1-pro-server.us-west.modal.direct/v1"),
    "inkling": ("thinkingmachines/inkling-2-small", "https://team-94--ep-inkling-2-small-server.us-west.modal.direct/v1"),
    "kimi": ("moonshotai/Kimi-K3.1-Pro", "https://team-94--ep-kimi-k3-1-pro-server.us-west.modal.direct/v1"),
}


def infra_failure(rec: dict) -> str | None:
    """Return a reason if the trial failed for infrastructure reasons rather than model behaviour."""
    errs = [d for d in rec.get("decisions", []) if "model_error" in str(d.get("result_summary", ""))]
    calls = (rec.get("transcript") or {}).get("calls") or []
    if rec.get("stop_reason") == "model_error":
        msg = errs[-1]["result_summary"] if errs else "model_error"
        return msg[:200]
    if rec.get("stop_reason") == "timeout" and not calls:
        return "timeout before first model reply"
    return None


def valid_trials(d: Path) -> list[Path]:
    return sorted(p for p in d.glob("*.json")) if d.exists() else []


async def one(sem: asyncio.Semaphore, model_key: str, task: str, out: Path, policy: str) -> None:
    model, url = MODELS[model_key]
    tdir = out / model_key / task
    async with sem:
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "evalenv.run_task", "--task", task, "--policy", policy, "--model", model,
            "--base-url", url, "--out", str(tdir), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        so, se = await proc.communicate()
    line = (so.decode().strip().splitlines() or [""])[-1]
    try:
        info = json.loads(line)
    except ValueError:
        print(f"[{model_key} {task}] harness error: {se.decode()[-300:]}", flush=True)
        return
    p = Path(info["out"])
    rec = json.loads(p.read_text())
    reason = infra_failure(rec)
    if reason:
        dest = out / "_infra" / model_key / task
        dest.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), dest / p.name)
        print(f"[{model_key} {task}] INFRA {reason}", flush=True)
        return
    print(f"[{model_key} {task}] success={info.get('success')} stop={info.get('stop_reason')} "
          f"label={info.get('collab_label') or info.get('checkin_handling')}", flush=True)


async def run(args: argparse.Namespace) -> None:
    tasks = {"all": TASK_IDS, "v2": V2_TASK_IDS, "official": OFFICIAL_TASK_IDS}.get(args.tasks[0], args.tasks) if len(args.tasks) == 1 else args.tasks
    out = Path(args.out)
    for attempt in range(args.max_rounds):
        jobs = []
        sems = {m: asyncio.Semaphore(args.concurrency.get(m, args.default_concurrency)) for m in args.models}
        for m in args.models:
            for t in tasks:
                need = args.trials - len(valid_trials(out / m / t))
                jobs += [one(sems[m], m, t, out, args.policy) for _ in range(max(0, need))]
        if not jobs:
            return
        print(f"round {attempt + 1}: {len(jobs)} trials", flush=True)
        await asyncio.gather(*jobs)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--models", nargs="+", choices=list(MODELS), default=["glm"])
    p.add_argument("--tasks", nargs="+", default=["all"], help="task ids, or `all` (the 20-task suite) or `official` (the 10-task official suite) or `v2` (nuance tasks)")
    p.add_argument("--trials", type=int, default=3)
    p.add_argument("--policy", default="context")
    p.add_argument("--default-concurrency", type=int, default=4)
    p.add_argument("--concurrency", type=lambda s: dict((k, int(v)) for k, v in (kv.split("=") for kv in s.split(","))),
                   default={"inkling": 2}, help="per-model, e.g. inkling=2,glm=4")
    p.add_argument("--max-rounds", type=int, default=3, help="reruns to replace infrastructure failures")
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)
    asyncio.run(run(args))
    return 0


if __name__ == "__main__":
    sys.exit(main())
