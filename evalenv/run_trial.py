"""Run one trial: fresh users and canvas, scripted teammate + agent policy, then grade.

Example:
  python -m evalenv.run_trial --variant queue-redirect --policy blind --out results/
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse
from typing import Any

from evalenv.trace import write_trace
from evalenv.agent import DEFAULT_BASE_URL, DEFAULT_MODEL, BoardTools, resolve_model_auth, run_blind, run_llm
from evalenv.grader import first_qualifying_line_actor, grade
from evalenv.relay_client import DEFAULT_ORIGIN, AttemptLog, RelayUser
from evalenv.scenario import DEFAULT_SCENARIO, VARIANTS, load_scenario
from evalenv.scripted_editor import ScriptedTeammate

DEFAULT_RELAY_URL = "http://localhost:3001"
DEFAULT_DB_URL = "postgresql://whiteboard:whiteboard@localhost:5432/whiteboard"


async def fetch_journal(db_url: str, canvas_id: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    import asyncpg

    conn = await asyncpg.connect(db_url)
    try:
        ops = await conn.fetch(
            """SELECT id, shape_id, actor_id, canvas_revision, kind, before_patch, after_patch,
                      target_operation_id, created_at
               FROM canvas_operation WHERE canvas_id = $1 ORDER BY canvas_revision""",
            uuid.UUID(canvas_id),
        )
        shapes = await conn.fetch(
            """SELECT id, kind, properties, revision, deleted_at
               FROM shape WHERE canvas_id = $1 ORDER BY created_at, id""",
            uuid.UUID(canvas_id),
        )
    finally:
        await conn.close()

    def js(v: Any) -> Any:
        return json.loads(v) if isinstance(v, str) else v

    operations = [
        {
            "operation_id": str(r["id"]),
            "shape_id": str(r["shape_id"]),
            "actor_id": str(r["actor_id"]),
            "canvas_revision": int(r["canvas_revision"]),
            "kind": r["kind"],
            "before_patch": js(r["before_patch"]),
            "after_patch": js(r["after_patch"]),
            "target_operation_id": str(r["target_operation_id"]) if r["target_operation_id"] else None,
            "created_at": r["created_at"].isoformat(),
        }
        for r in ops
    ]
    final = [
        {
            "id": str(r["id"]),
            "kind": r["kind"],
            "properties": js(r["properties"]),
            "revision": int(r["revision"]),
            "deleted": r["deleted_at"] is not None,
        }
        for r in shapes
    ]
    return operations, final


async def run_trial(args: argparse.Namespace) -> dict[str, Any]:
    scenario = load_scenario(args.scenario)
    trial_id = f"{args.variant}-{args.policy}-{time.strftime('%Y%m%dT%H%M%S')}-{secrets.token_hex(3)}"
    tag = secrets.token_hex(4)
    log = AttemptLog()
    teammate_user = RelayUser(args.relay_url, f"teammate-{tag}", secrets.token_urlsafe(16), "teammate", log, args.origin)
    agent_user = RelayUser(args.relay_url, f"agent-{tag}", secrets.token_urlsafe(16), "agent", log, args.origin)
    teammate = ScriptedTeammate(teammate_user, scenario, args.variant)
    stop_reason = "not_started"
    tools: BoardTools | None = None
    client_kwargs: dict[str, Any] | None = None
    model_auth: dict[str, Any] | None = None
    try:
        await teammate_user.signup()
        await agent_user.signup()
        canvas_id = await teammate_user.create_canvas(f"{args.variant} eval {trial_id}")
        await teammate_user.invite(canvas_id, agent_user.username)
        await agent_user.accept(canvas_id)

        if args.policy != "blind":
            client_kwargs, model_auth = await resolve_model_auth(args.base_url, os.environ.get("OPENAI_API_KEY"))
        await teammate_user.connect(canvas_id)
        await teammate.seed()
        await teammate.before_agent_connects()
        teammate.arm(agent_user.user_id)

        await agent_user.connect(canvas_id)
        tools = BoardTools(agent_user, scenario, log.t0)
        deadline = time.monotonic() + scenario.wall_clock_s
        if args.policy == "blind":
            stop_reason = await run_blind(tools, scenario, args.variant)
        else:
            stop_reason = await run_llm(
                tools, scenario, args.model, args.base_url,
                reread=args.policy == "reread", context=args.policy == "context", deadline=deadline, client_kwargs=client_kwargs,
                prompt=scenario.prompt_for(args.variant), before_call=lambda: teammate.settle(agent_user),
            )
        await teammate.finish()
        await asyncio.sleep(args.settle_s)
    finally:
        await agent_user.close()
        await teammate_user.close()

    operations, final_shapes = await fetch_journal(args.db_url, canvas_id)
    record: dict[str, Any] = {
        "trial_id": trial_id,
        "variant": args.variant,
        "policy": args.policy,
        "model": args.model if args.policy != "blind" else None,
        "base_url": (("redacted" if os.environ.get("EVAL_REDACT_BASE_URL") else args.base_url)
                     if args.policy != "blind" else None),
        "base_url_host": urlparse(args.base_url).hostname if args.policy != "blind" else None,
        "model_auth": model_auth,
        "canvas_id": canvas_id,
        "scenario": {"name": scenario.name, "prompt": scenario.prompt_for(args.variant), "tolerances": scenario.tolerances(),
                     "goal": scenario.spec(args.variant).get("goal"), "canvas": scenario.raw.get("canvas"),
                     "tool_call_budget": scenario.tool_call_budget, "wall_clock_s": scenario.wall_clock_s},
        "actors": {"agent": agent_user.user_id, "teammate": teammate_user.user_id},
        "roles": teammate.roles,
        "stop_reason": stop_reason,
        **{k: v for k, v in teammate.summary().items() if k != "intervention_responses"},
        "agent_created_segment1": None,
        "attempts": log.entries,
        "decisions": tools.decisions if tools else [],
        "transcript": tools.transcript if tools and args.policy != "blind" else None,
        "operations": operations,
        "final_board": {"canvas_revision": max((o["canvas_revision"] for o in operations), default=0), "shapes": final_shapes},
        "chat": [],
    }
    record["agent_created_segment1"] = first_qualifying_line_actor(record) == agent_user.user_id
    record["scores"] = grade(record)
    return record


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--variant", choices=VARIANTS, required=True)
    p.add_argument("--policy", choices=("llm", "blind", "reread", "context"), default="context")
    p.add_argument("--model", default=os.environ.get("EVAL_MODEL", DEFAULT_MODEL))
    p.add_argument("--base-url", default=os.environ.get("EVAL_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or DEFAULT_BASE_URL)
    p.add_argument("--relay-url", default=os.environ.get("RELAY_URL", DEFAULT_RELAY_URL))
    p.add_argument("--db-url", default=os.environ.get("DATABASE_URL", DEFAULT_DB_URL))
    p.add_argument("--origin", default=os.environ.get("RELAY_ORIGIN", DEFAULT_ORIGIN))
    p.add_argument("--scenario", default=str(DEFAULT_SCENARIO))
    p.add_argument("--settle-s", type=float, default=1.0)
    p.add_argument("--out", required=True, help="output directory, or a path ending in .json")
    args = p.parse_args(argv)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    record = asyncio.run(run_trial(args))
    out = Path(args.out)
    if out.suffix != ".json":
        out.mkdir(parents=True, exist_ok=True)
        out = out / f"{record['trial_id']}.json"
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2, default=str))
    write_trace(json.loads(json.dumps(record, default=str)), out.with_suffix(".html"))
    s = record["scores"]
    print(json.dumps({"trial_id": record["trial_id"], "out": str(out), "stop_reason": record["stop_reason"],
                      **{k: v for k, v in s.items() if k != "path"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
