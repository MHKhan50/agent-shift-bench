"""Figure for the local-model study: wrong or stale results reported, by model and by drift."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

s = pd.read_csv("results_llm/summary.csv")
d = pd.read_csv("results_llm/summary_by_drift.csv")
fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
models = sorted(s.model.unique())
x = np.arange(len(models))
for off, p, c in ((-0.2, "plain", "#C8312B"), (0.2, "contract", "#1F5FAD")):
    r = s[s.prompt == p].set_index("model").loc[models]
    ax[0].bar(x + off, r.false_success, 0.4, color=c, label=f"{p} prompt",
              yerr=[r.false_success - r.false_success_lo, r.false_success_hi - r.false_success], capsize=3)
ax[0].axhline(0.037, color="#7BC86C", lw=2, ls="--", label="contract_guard (code)")
ax[0].set_xticks(x, models, rotation=20); ax[0].set_ylabel("Share of episodes"); ax[0].set_ylim(0, 1)
ax[0].set_title("Wrong or stale result reported, by model"); ax[0].legend(frameon=False, fontsize=9)
p = d.groupby(["drift", "prompt"]).apply(lambda g: np.average(g.false_success, weights=g.episodes)).unstack()
p = p.sort_values("contract")
y = np.arange(len(p))
ax[1].barh(y - 0.2, p["plain"], 0.4, color="#C8312B", label="plain prompt")
ax[1].barh(y + 0.2, p["contract"], 0.4, color="#1F5FAD", label="contract prompt")
ax[1].set_yticks(y, p.index.str.replace("_", " ")); ax[1].set_xlim(0, 1)
ax[1].set_title("Wrong or stale result reported, by drift (all models)"); ax[1].legend(frameon=False, fontsize=9)
fig.tight_layout(); fig.savefig("results_llm/llm_false_success.png", dpi=150)
