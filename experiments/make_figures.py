import csv, os
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
H = os.path.dirname(__file__); rows = [r for r in csv.DictReader(open(f"{H}/../results/fault_injection.csv")) if r["fault"] == "single"]
designs = ["D0 in-place single slot", "D1 A/B + flag, trusting boot", "D2 A/B + redundant CRC metadata + verify + rollback"]
short = ["D0\nin-place", "D1\nA/B + flag", "D2\nA/B + CRC meta\n+ verify + rollback"]
cols = {"OK_OLD": "#61a5c2", "OK_NEW": "#1b7f5c", "BRICKED": "#c0392b", "BOOTED_UNVERIFIED": "#e67e22", "STUCK_IN_BAD_IMAGE": "#8e44ad"}
fig, ax = plt.subplots(1, 4, figsize=(15, 4.3), gridspec_kw={"width_ratios": [1, 1, 1, 1.15]})
for a, sc in zip(ax[:3], ("power-loss", "corrupt-download", "bad-firmware")):
    for i, d in enumerate(designs):
        r = next(x for x in rows if x["design"] == d and x["scenario"] == sc); n = int(r["cases"]); bot = 0
        for k, c in cols.items():
            v = int(r[k]) / n
            if v: a.bar(i, v, bottom=bot, color=c, label=None); bot += v
        a.text(i, 1.03, "no loss:\n" + r["no_fault_outcome"].replace("_", " ").lower(), ha="center", fontsize=6.5)
    a.set_xticks(range(3)); a.set_xticklabels(short, fontsize=7); a.set_ylim(0, 1.2); a.set_title(f"scenario: {sc}\n(all single power-loss points x 3 torn modes)", fontsize=9)
ax[0].set_ylabel("share of fault cases")
from matplotlib.patches import Patch
fig.legend([Patch(color=c) for c in cols.values()], [k.replace("_", " ").lower() for k in cols], loc="lower center", ncol=5, fontsize=8, frameon=False)
abl = [r for r in csv.DictReader(open(f"{H}/../results/fault_injection.csv")) if r["fault"] == "single" and r["scenario"] == "power-loss" and r["design"].startswith("D2")]
names = ["full D2", "no metadata\nCRC", "one metadata\nsector"]; order = [r for k in ("D2 A/B", "D2 ablation: no metadata CRC", "D2 ablation: single") for r in abl if r["design"].startswith(k)]
ax[3].bar(range(3), [int(r["OK_NEW"]) for r in order], color="#1b7f5c"); ax[3].set_xticks(range(3)); ax[3].set_xticklabels(names, fontsize=8)
ax[3].set_ylabel("post-commit cases that keep the new image\n(max 12)"); ax[3].set_title("What each D2 ingredient buys\n(power-loss scenario)", fontsize=9)
plt.tight_layout(rect=(0, 0.06, 1, 1)); os.makedirs(f"{H}/../figures", exist_ok=True); plt.savefig(f"{H}/../figures/fig_ota.png", dpi=160)
