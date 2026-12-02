"""Exhaustive single- and double-fault injection for 3 designs + 3 ablations x 3 scenarios."""
import csv, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from otalab.designs import ABLATIONS, DESIGNS
from otalab.harness import SCENARIOS, inject_all, inject_double
OUT = os.path.join(os.path.dirname(__file__), "..", "results"); os.makedirs(OUT, exist_ok=True)
KEYS = ["cases", "OK_OLD", "OK_NEW", "BRICKED", "BOOTED_UNVERIFIED", "STUCK_IN_BAD_IMAGE", "ran_unverified_image"]
rows = []
for D in (*DESIGNS, *ABLATIONS):
    for sc in SCENARIOS:
        r = inject_all(D, sc)
        nf = next((k.split(":")[1] for k in r if k.startswith("no_fault:")), "")
        rows.append(dict(design=D.name, scenario=sc, fault="single", no_fault_outcome=nf, **{k: r.get(k, 0) for k in KEYS}, retry_ok=r.get("retry_ok", ""), retry_cases=r.get("retry_cases", "")))
        if D in (DESIGNS[2], *ABLATIONS):      # D0/D1 never write flash while booting: no second fault to inject
            r2 = inject_double(D, sc)
            rows.append(dict(design=D.name, scenario=sc, fault="double", no_fault_outcome="", **{k: r2.get(k, 0) for k in KEYS}, retry_ok="", retry_cases=""))
    print(D.name, flush=True)
with open(f"{OUT}/fault_injection.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
