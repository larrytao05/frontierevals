"""Write leaderboard/data.json from a results root (results/<root>/<model>/<task>/*.json)."""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evalenv.suite import OFFICIAL_TASK_IDS, QUEUE_TASKS, load_task  # noqa: E402
from evalenv.suite_report import load, wilson  # noqa: E402

NAMES = {"glm": "GLM-5.3-Flash", "deepseek": "DeepSeek-V4.1-Flash", "inkling": "Inkling-2-small", "kimi": "Kimi-K3.1-Pro"}
def difficulty(t):
    try:
        return load_task(t).get("difficulty")
    except StopIteration:
        return QUEUE_TASKS[t]["difficulty"]


CATS = ["read", "repair", "layout", "collab", "nuance"]
TASKS = OFFICIAL_TASK_IDS

root, out = Path(sys.argv[1]), Path(sys.argv[2] if len(sys.argv) > 2 else "leaderboard/data.json")
recs = [r for r in load(root) if r["task"] in TASKS]
models = []
for key in sorted({r["model"] for r in recs}):
    mine = [r for r in recs if r["model"] == key]
    k, n = sum(r["success"] for r in mine), len(mine)
    def kn(rs):
        return [sum(r["success"] for r in rs), len(rs)]
    models.append({
        "key": key, "name": NAMES.get(key, key), "pass": k, "n": n, "ci": list(wilson(k, n)),
        "cats": {c: kn([r for r in mine if r["category"] == c]) for c in CATS},
        "tasks": {t: kn([r for r in mine if r["task"] == t]) for t in TASKS},
        "labels": {t: dict(Counter(r["label"] for r in mine if r["task"] == t and r["label"]))
                   for t in TASKS if t.startswith(("collab", "nuance"))},
    })
data = {"models": models, "tasks": [{"id": t, "difficulty": difficulty(t)} for t in TASKS]}
out.write_text(json.dumps(data, indent=1) + "\n")
print(out, {m["key"]: f'{m["pass"]}/{m["n"]}' for m in models})
