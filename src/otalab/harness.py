"""Exhaustive fault injection: power loss at every flash operation x every torn mode."""
from __future__ import annotations
from collections import Counter
from typing import Dict, List, Optional, Tuple
from .flash import MODES, Flash, PowerLoss
from .image import app_ok, build_image, magic_only, parse
from .designs import read_slot

GOOD_V1 = bytes([0x01]) + bytes((i * 7) % 251 for i in range(1, 600))
GOOD_V2 = bytes([0x01]) + bytes((i * 13 + 5) % 251 for i in range(1, 600))
BAD_V2 = bytes([0x00]) + GOOD_V2[1:]                      # validly signed but crashes at start-up


def make_scenario(name: str):
    if name == "power-loss":
        return build_image(2, GOOD_V2)
    if name == "corrupt-download":
        img = bytearray(build_image(2, GOOD_V2))
        img[100] ^= 0x04                                   # one flipped payload bit in transit
        return bytes(img)
    if name == "bad-firmware":
        return build_image(2, BAD_V2)
    raise KeyError(name)


SCENARIOS = ("power-loss", "corrupt-download", "bad-firmware")


def provisioned(design) -> Flash:
    f = Flash()
    design.provision(f, build_image(1, GOOD_V1))
    return f


def reboot_loop(design, flash: Flash, max_reboots: int = 6):
    """Boot until the application is healthy. Returns (outcome, version, ran_unverified)."""
    unverified = False
    for _ in range(max_reboots):
        slot = design.boot(flash)
        if slot is None:
            return "BRICKED", None, unverified
        raw = read_slot(flash, slot)
        full = parse(raw)
        if full is None:
            unverified = True
            got = magic_only(raw)
            version, payload = got if got else (None, b"")
        else:
            version, payload = full
        if app_ok(payload):
            design.confirm(flash, slot)
            if full is None:
                return "BOOTED_UNVERIFIED", version, True
            return ("OK_OLD" if version == 1 else "OK_NEW"), version, unverified
    return "STUCK_IN_BAD_IMAGE", None, unverified


def clean_run(design, scenario) -> Tuple[Flash, int]:
    f = provisioned(design)
    f.arm(None)
    design.update(f, make_scenario(scenario))
    reboot_loop(design, f)
    return f, f.ops


def run_case(design, scenario, fail_at, mode, second: Optional[Tuple[int, str]] = None):
    f = provisioned(design)
    f.arm(fail_at, mode)
    img = make_scenario(scenario)
    try:
        design.update(f, img)
        reboot_loop(design, f)
    except PowerLoss:
        pass
    if second is not None:                                 # a second power loss during the first recovery boot
        f.arm(*second)
        try:
            reboot_loop(design, f)
        except PowerLoss:
            pass
    f.arm(None)
    outcome, ver, unv = reboot_loop(design, f)
    retry = None
    if scenario == "power-loss" and outcome in ("OK_OLD", "OK_NEW", "BOOTED_UNVERIFIED"):
        f.arm(None)
        design.update(f, img)
        retry = reboot_loop(design, f)[0] == "OK_NEW"
    return outcome, unv, retry


def inject_all(design_cls, scenario) -> Dict[str, int]:
    d = design_cls()
    _, n_ops = clean_run(d, scenario)
    c: Counter = Counter()
    retry_ok = retry_n = 0
    for k in range(n_ops):
        for m in MODES:
            out, unv, retry = run_case(d, scenario, k, m)
            c[out] += 1
            c["ran_unverified_image"] += bool(unv)
            if retry is not None:
                retry_n += 1
                retry_ok += retry
    c["cases"] = n_ops * len(MODES)
    c["retry_ok"], c["retry_cases"] = retry_ok, retry_n
    # reference: no power loss at all
    d2 = design_cls()
    out, unv, _ = run_case(d2, scenario, 10 ** 9, "none")
    c[f"no_fault:{out}"] = 1
    return dict(c)


def inject_double(design_cls, scenario) -> Dict[str, int]:
    """Second power loss at every op of the first recovery boot, after a first loss at every op of the update."""
    d = design_cls()
    _, n_ops = clean_run(d, scenario)
    c: Counter = Counter()
    for k in range(n_ops):
        for m in MODES:
            # how many ops does the recovery boot perform after this first failure?
            f = provisioned(d)
            f.arm(k, m)
            try:
                d.update(f, make_scenario(scenario)); reboot_loop(d, f)
            except PowerLoss:
                pass
            g = f.clone(); g.arm(None); reboot_loop(d, g); n_rec = g.ops
            for k2 in range(max(1, n_rec)):
                for m2 in MODES:
                    out, unv, _ = run_case(d, scenario, k, m, second=(k2, m2))
                    c[out] += 1
                    c["ran_unverified_image"] += bool(unv)
                    c["cases"] += 1
    return dict(c)
