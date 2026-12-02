"""Infographic and animated replay for ota-power-loss-lab. Stats come from results/fault_injection.csv;
the animation replays the real harness: power cut (torn mode 'half') at every flash operation of an update."""
import os, sys, csv
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "src"))
from media_kit import *
from matplotlib.patches import Polygon
from otalab.flash import Flash, PowerLoss, SECTOR, N_SECTORS
from otalab.designs import D0, D2, read_slot
from otalab.harness import provisioned, make_scenario, reboot_loop, clean_run
from otalab.image import parse
FIG = os.path.join(HERE, "..", "figures"); RES = os.path.join(HERE, "..", "results")


def make_infographic():
    R = list(csv.DictReader(open(os.path.join(RES, "fault_injection.csv"))))
    d0 = [r for r in R if r["design"].startswith("D0") and r["scenario"] == "power-loss"][0]
    d2 = [r for r in R if r["design"].startswith("D2 A/B") and r["fault"] in ("single", "double")]
    cases = sum(int(r["cases"]) for r in d2); bricks = sum(int(r["BRICKED"]) for r in d2)
    ab = [r for r in R if r["design"].endswith("single metadata sector") and r["scenario"] == "power-loss" and r["fault"] == "single"][0]
    infographic(os.path.join(FIG, "infographic.png"), kicker="ota-power-loss-lab  |  firmware integrity",
        title="You are updating a device in a field with no one around. The lights flicker. Does it wake up?",
        story="Think of rewriting a page of a notebook with a pen that can fail mid-word. If you tear out the old page first and the pen dies, you have no page at all. "
              "Firmware updates work the same way. This lab cuts the power at every single step of three update designs, again and again, and counts which ones leave a dead device.",
        steps=[("Break it everywhere", "A flash-memory model loses power at every erase and program step, in three ways the chip could fail."),
               ("Reboot and judge", "After each cut the device restarts. Does it run the old version, the new one, nothing, or something corrupted?"),
               ("Remove one ingredient", "Take away checksums, a second metadata copy or image checks, and see exactly what each one was protecting.")],
        stats=[(f"{d0['BRICKED']} of {d0['cases']}", "power-cut points that brick a device when the new image is written over the old one"),
               (f"{bricks} of {cases}", "bricked, with no unverified boots or stuck devices, for the signed A/B design with rollback (single and double faults)"),
               (f"{ab['OK_NEW']} of 12", "post-commit cases that keep the new image when there is only one metadata sector (full design: 12 of 12)")],
        caveat="A model of flash, not a real flash controller: three torn-write modes, no wear, an HMAC standing in for a signature, one tiny image. "
               "Exhaustive here means every operation in these scenarios, not every fault a real chip could have.",
        accent="coral", repo="github.com/olamida/ota-power-loss-lab")


BLOCK = [("M0", 0), ("M1", 1), ("A0", 2), ("A1", 3), ("A2", 4), ("A3", 5), ("B0", 6), ("B1", 7), ("B2", 8), ("B3", 9)]


def sector_state(mem, s):
    sec = bytes(mem[s * SECTOR:(s + 1) * SECTOR])
    erased = all(b == 0xFF for b in sec)
    if s < 2:
        return "meta" if not erased else "erased"
    slot = 0 if s < 6 else 1
    full = parse(bytes(mem[(2 if slot == 0 else 6) * SECTOR:(2 if slot == 0 else 6) * SECTOR + 4 * SECTOR]))
    if full is not None:
        return "old" if full[0] == 1 else "new"
    return "erased" if erased else "partial"


COL = {"erased": "#e7e2d6", "old": "#4361ee", "new": "#2a9d4a", "partial": "#e09f1f", "meta": "#7b5ea7"}
LBL = {"erased": "empty", "old": "version 1", "new": "version 2", "partial": "half-written", "meta": "boot records"}


def run_k(design, k, mode="half"):
    f = provisioned(design); f.arm(k, mode)
    try:
        design.update(f, make_scenario("power-loss")); hit = False
    except PowerLoss:
        hit = True
    snap = bytearray(f.mem)
    f.arm(None)
    out, _, _ = reboot_loop(design, f)
    return hit, snap, out, bytearray(f.mem)


def make_animation():
    designs = [("In-place update (D0)", D0()), ("A/B + checks + rollback (D2)", D2())]
    nops = max(clean_run(d, "power-loss")[1] for _, d in designs)
    runs = [[run_k(d, k) for k in range(nops)] for _, d in designs]
    PH = 4
    fig, _, _ = stage(10.4, 5.6, "Pull the plug at every step", "Real harness replay: power is cut at flash operation k of an update (torn mode: half-written)")
    axs = [fig.add_axes([0.04 + 0.49 * i, 0.30, 0.45, 0.46]) for i in range(2)]
    arts = []
    tally = [{"OK_OLD": 0, "OK_NEW": 0, "BRICKED": 0} for _ in range(2)]
    for ax, (nm, _) in zip(axs, designs):
        ax.set_xlim(0, 10); ax.set_ylim(-3.1, 2.6); ax.axis("off")
        ax.text(0, 2.5, nm, fontsize=12.5, fontweight="bold", va="top")
        rects = []
        for j, (lab, s) in enumerate(BLOCK):
            r = Rectangle((j + 0.05, 0.2), 0.88, 1.2, fc=COL["erased"], ec="#b9b2a3", lw=1); ax.add_patch(r); rects.append(r)
            ax.text(j + 0.49, -0.2, lab, ha="center", va="top", fontsize=8.5, color=MUTED)
        bolt = Polygon([[0, 0]], closed=True, fc="#f4c20d", ec=INK, lw=1, zorder=5); ax.add_patch(bolt)
        badge = ax.text(5, -1.35, "", ha="center", va="center", fontsize=14, fontweight="bold", color="white",
                        bbox=dict(boxstyle="round,pad=0.45", fc=MUTED, ec="none"))
        tl = ax.text(5, -2.6, "", ha="center", va="center", fontsize=10.5, color=INK)
        arts.append((rects, bolt, badge, tl))
    prog = fig.add_axes([0.04, 0.215, 0.92, 0.025]); prog.set_xlim(0, nops); prog.set_ylim(0, 1); prog.axis("off")
    prog.add_patch(Rectangle((0, 0), nops, 1, fc="#e7e2d6", ec="none")); pf = Rectangle((0, 0), 0, 1, fc=ACC["indigo"], ec="none"); prog.add_patch(pf)
    ptxt = fig.text(0.04, 0.255, "", fontsize=10, color=MUTED)
    lg = fig.text(0.96, 0.255, "  ".join(f"{LBL[k]}" for k in ("old", "new", "partial", "erased")), fontsize=1, alpha=0)
    for i, k in enumerate(("old", "new", "partial", "erased")):
        fig.patches.append(Rectangle((0.04 + 0.16 * i, 0.10), 0.014, 0.025, transform=fig.transFigure, fc=COL[k], ec="#b9b2a3"))
        fig.text(0.06 + 0.16 * i, 0.112, LBL[k], fontsize=9, va="center", color=MUTED)
    ct = caption(fig, "", y=0.035)
    order = []
    for k in range(nops):
        order += [(k, p) for p in range(PH)]
    counted = set()

    def upd(i):
        k, p = order[min(i, len(order) - 1)]
        pf.set_width(k + (p + 1) / PH); ptxt.set_text(f"power cut at flash operation {k + 1} of {nops}   |   cuts survived so far, left design: {sum(tally[0].values())}, right design: {sum(tally[1].values())}")
        for di, (rects, bolt, badge, tl) in enumerate(arts):
            hit, snap, out, final = runs[di][k]
            if (di, k) not in counted and p == PH - 1:
                counted.add((di, k)); tally[di][out] = tally[di].get(out, 0) + 1
            mem = provisioned(designs[di][1]).mem if p == 0 else (snap if p == 1 else (snap if p == 2 else final))
            for r, (_, s) in zip(rects, BLOCK):
                r.set_facecolor(COL[sector_state(mem, s)])
            if p == 1 and hit:
                x = 5.0 + (k % 5) * 0.0
                bolt.set_xy([[4.5, 2.2], [5.4, 2.2], [5.0, 1.75], [5.6, 1.75], [4.7, 1.55], [5.0, 1.95], [4.4, 1.95]]); bolt.set_visible(False)
            bolt.set_visible(False)
            if p == 0:
                badge.set_text("updating..."); badge.get_bbox_patch().set_facecolor(MUTED)
            elif p == 1:
                badge.set_text("POWER LOST" if hit else "update finished"); badge.get_bbox_patch().set_facecolor("#f4b400" if hit else ACC["green"])
                if hit: badge.set_color(INK)
            else:
                badge.set_color("white")
                badge.set_text({"OK_OLD": "OK  (old version)", "OK_NEW": "OK  (new version)", "BRICKED": "BRICKED"}.get(out, out))
                badge.get_bbox_patch().set_facecolor(ACC["coral"] if out == "BRICKED" else (ACC["green"] if out == "OK_NEW" else ACC["indigo"]))
            n = sum(tally[di].values()); br = tally[di]["BRICKED"]
            tl.set_text(f"bricked so far: {br} of {n} cuts")
            tl.set_color(ACC["coral"] if br else ACC["green"])
        ct.set_text("Left: one slot, overwritten in place.  Right: two slots, signed image, redundant boot records, rollback.")
    sz = render_gif(fig, upd, len(order), os.path.join(FIG, "anim_power_cut.gif"), fps=6, colors=64, hold_last=12)
    print("gif bytes", sz, "frames", len(order), "nops", nops, tally)


if __name__ == "__main__":
    make_infographic(); make_animation()
