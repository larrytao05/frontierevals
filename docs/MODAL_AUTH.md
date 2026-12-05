# How model auth to the Team 94 Modal endpoint was fixed

**Symptom.** The GLM endpoint answers `{"error":"proxy auth required"}` without credentials. Valkyrie run
`ea5a2dd1-5f9c-4a8d-aeec-540d5d9be9a6` ran end to end, but every model call returned **401**, so the trial
scored as `model_error`.

**Cause.** The endpoint uses [Modal proxy auth](https://modal.com/docs/guide/webhook-proxy-auth), which
expects `Modal-Key: wk-…` and `Modal-Secret: ws-…` headers. The `modal-model-key` secret holds the full proxy
token as `wk-<id>.ws-<secret>` (two halves joined by a period). The harness split combined tokens only on `:`.
It therefore didn't recognize the period form and sent the whole value as an OpenAI bearer token, which the
proxy rejected.

**Fix** (`evalenv/agent.py`):

1. `model_client_kwargs` splits a `wk-…` key once on `.ws-` (or `:ws-` / `:`). It sends the halves as
   `Modal-Key`/`Modal-Secret` via the OpenAI client's `default_headers`. It also accepts explicit
   `MODAL_KEY`/`MODAL_SECRET`, which are sent only to `*.modal.direct` / `*.modal.run` hosts. Any other key
   is sent as a bearer token.
2. Before the trial, `resolve_model_auth` probes `GET {base_url}/models` with each plausible scheme and uses the
   first one that returns 200. It writes only non-secret facts into the trial record's `model_auth`: the key's
   format (prefix, length, separators) and the HTTP status per scheme. The credential is never logged.
3. Runs pass `-s EVAL_BASE_URL modal-base-url`. The agent's `run.sh` uses that secret as the base URL instead
   of the `base_url` kwarg default. The secret's value differs from the default URL. This was changed together
   with item 1, so it is untested whether the default URL alone would also work.

**Result.** Runs `94d58b4b…`, `a8c10ad4…` and `afc415d1…` authenticated with
`model_auth = {"scheme": "modal_proxy_headers", "probes": {"modal_proxy_headers": 200}}` and produced real
model trajectories (see [RUNNING.md](RUNNING.md#runs)).

**If it breaks again:** check `model_auth` in `trial.json`. If every scheme returns 401, confirm the token is
still active in Modal's `main` environment, then save a fresh combined token with
`valk secret set modal-model-key`.
