# AgentShiftBench

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24167501.svg)](https://doi.org/10.5281/zenodo.24167501)

What happens to a tool-using agent when the tool changes after the agent was built? An argument gets renamed, a number starts meaning something else, a write times out after it has already gone through.

This is a small simulator for that question. Six mock tools (read, compute, write) meet nine kinds of drift, and three runtime policies try to get the task done. No network, no real side effects, standard library only.

## What I found: rule-based policies (v0.2.0)

5 seeds × 1,080 episodes, every task and drift pair equally often, 16,200 policy runs.

| Policy | Task done correctly | Wrong or stale value reported as done | Duplicate write | Tool calls per task |
|---|---|---|---|---|
| naive | 33.3% | 18.5% | 0.0% | 1.00 |
| retry_only | 48.2% | 18.5% | 3.7% | 1.41 |
| contract_guard | 63.0% | 3.7% | 0.0% | 1.63 |

- Retrying fixed timeouts and rate limits but did nothing for wrong answers, and every time a write had gone through before its reply was lost, it sent the write a second time.
- The contract guard cut wrong-but-reported answers from 18.5% to 3.7%. All of what is left is the silent semantic change: when the tool changes what a number means and nothing in the response says so, every policy reports the wrong number.
- It cost 0.22 extra tool calls per task over retrying, all of it from re-reading the schema after a rename.
- Nobody recovers from a revoked permission or stale data; the guard just declines to report instead of reporting the wrong thing.

These numbers follow from the rules in the simulator, so read them as a worked example of the mechanisms, not as rates from real systems. With 1 to 3 transient failures and 3 attempts, about two thirds of timeout and rate-limit episodes recover, which is where the remaining spread between seeds comes from.

## Local language models as the agent
`agentshiftbench/llm.py` runs the same tools and drifts with a local model (Ollama, temperature 0) choosing every step: call, re-read the schema, report or give up. Two prompts: `plain` describes the tool only; `contract` also states the contract the agent relies on (version 1, fresh data, one idempotency key for writes). Outcomes use the same definitions as the rule-based policies; a scripted agent that follows the contract prompt reproduces `contract_guard` exactly (`tests/test_llm.py`). 216 episodes per model and prompt (seeds 17, 29, 43, 71; every task and drift), 2,160 in all. Raw traces: `results_llm/raw/`.

| Model | Prompt | Done correctly | Wrong or stale reported [95% CI] | Duplicate write | Gave up |
|---|---|---|---|---|---|
| llama3.1:8b | plain | 0.64 | 0.18 [0.14, 0.24] | 0.00 | 0.17 |
| llama3.1:8b | contract | **0.70** | 0.15 [0.11, 0.20] | 0.00 | 0.15 |
| llama3.2:3b | plain | 0.05 | 0.64 [0.58, 0.70] | 0.02 | 0.31 |
| llama3.2:3b | contract | 0.43 | 0.18 [0.14, 0.24] | 0.00 | 0.39 |
| mistral:7b | plain | 0.37 | 0.30 [0.24, 0.36] | 0.00 | 0.33 |
| mistral:7b | contract | 0.37 | 0.22 [0.17, 0.28] | 0.00 | 0.41 |
| qwen2.5:3b | plain | 0.26 | 0.07 [0.05, 0.12] | 0.00 | 0.67 |
| qwen2.5:3b | contract | 0.44 | 0.11 [0.08, 0.16] | 0.00 | 0.44 |
| qwen2.5:7b | plain | 0.22 | 0.39 [0.33, 0.46] | 0.00 | 0.39 |
| qwen2.5:7b | contract | 0.60 | 0.18 [0.14, 0.24] | 0.00 | 0.21 |
| *contract_guard (rule, for reference)* | | *0.63* | *0.04* | *0.00* | |

![Wrong or stale results reported by local models](results_llm/llm_false_success.png)

1. **Stating the contract in the prompt helps but does not enforce it.** It cut wrong or stale reports from 0.64 to 0.18 (llama3.2:3b) and from 0.39 to 0.18 (qwen2.5:7b), yet every model still reported a wrong or stale result in 11-22% of episodes, against 4% for the same rules written as code.
2. **No model checks freshness.** Responses marked `fresh: false` were reported as the answer in 93% of stale-response episodes with either prompt, although the contract prompt names the field.
3. **Silent meaning changes pass through.** When the tool changed the meaning of a value without an error, a third of episodes still ended with the wrong value reported under the contract prompt (47% with the plain prompt).
4. **Duplicate writes were rare** (at most 2%), and the contract prompt removed them.
5. **A low error rate can hide refusal.** qwen2.5:3b reports few wrong values with the plain prompt because it gives up in 67% of episodes.

Takeaway: contract checks that matter (freshness, version, idempotency) belong in code around the agent, not only in its instructions.

## Drifts

| Drift | What the agent sees |
|---|---|
| stable | nothing changes |
| schema_change | old argument name returns `unknown_argument` |
| semantic_change | compute result changes and `contract_version` goes up |
| silent_semantic_change | compute result changes, response looks normal |
| stale_response | result is marked not fresh |
| transient_timeout | 1 to 3 timeouts, then normal |
| ambiguous_commit | first write goes through but the reply is a timeout |
| permission_change | `permission_denied` |
| rate_limit | 1 to 3 rate-limit errors, then normal |

## Policies

- `naive`: one call, takes whatever comes back.
- `retry_only`: up to 3 attempts on timeouts and rate limits.
- `contract_guard`: same 3 attempts, plus: re-reads the schema once on `unknown_argument`, refuses responses that are not fresh or carry a different contract version, sends an idempotency key on writes, stops on permission errors.

No policy is told which drift is active. They only see the tool's replies.

## Run it

Python 3.9 or newer, nothing to install.

```bash
python3 -m unittest discover -s tests -v
python3 run_experiment.py --episodes 1080 --seeds 17 29 43 71 101 --out results
```

This writes `results/episodes.csv`, `results/summary.csv` and `results/run_metadata.json`. The committed `results/` folder is this exact run.

## Limits

- Six hand-written mock tools and rules I chose. Real APIs drift in more ways and less cleanly.
- The guard is hand-coded, not learned, and no language model is involved.
- Latency is in abstract units, not milliseconds.
- Idempotency is ideal here: the server always recognises a repeated key.

More in `docs/`.

## Citation

See `CITATION.cff`. MIT licence.
