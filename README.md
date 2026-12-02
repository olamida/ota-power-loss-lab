# ota-power-loss-lab

![ci](https://github.com/olamida/ota-power-loss-lab/actions/workflows/ci.yml/badge.svg)

**Question:** which ingredients of a firmware over-the-air (OTA) update design actually keep a device from being bricked, and can that be
shown by *exhaustive* fault injection instead of argument? Pure Python (standard library only for the lab itself), no hardware.

![results](figures/fig_ota.png)

## At a glance

![Infographic summarising the ota-power-loss-lab results](figures/infographic.png)

![Animation: Replay of the repo's A/B update simulator with a power cut injected.](figures/anim_power_cut.gif)

*Replay of the repo's A/B update simulator with a power cut injected. Regenerate with `python experiments/make_media.py`.*

## Research context

**Problem.** Field devices (meters, sensors, gateways, drones) are updated over the air precisely because nobody can visit them. An update interrupted by power loss, a corrupted download or a faulty release can brick the device and force a site visit. **Decision it informs:** which update-design ingredients (A/B slots, redundant metadata, image verification, trial boot with rollback) are *necessary*, shown by exhaustive fault injection instead of argument.

**Published methods this repository implements or compares.**
* **The IETF SUIT firmware-update architecture** (RFC 9019) and **manifest information model** (RFC 9124) state the robustness, authentication and rollback requirements that the designs are measured against.
* **Bootloader practice** (the MCUboot design: swap, test and confirm modes, image trailer) is the real-world counterpart of designs D1 and D2.
* **Exhaustive fault injection**: power loss at *every* flash operation in three torn-write modes, plus double faults during recovery and update retries.

**Industry tools this maps to (next steps, not used here).** MCUboot with Zephyr DFU, vendor bootloaders (for example the Silicon Labs Gecko Bootloader), SUIT manifest tooling, Renode or QEMU for flash fault emulation, and real power-cut rigs on the target flash. None is used here.

**Open research questions.**
* How do torn-write patterns measured on a real flash part compare with the three-mode abstraction?
* Which additional failure modes appear with anti-rollback counters and asymmetric signatures (for example Ed25519) instead of the HMAC stand-in?
* Do the guarantees survive delta updates, multi-sector erase granularity and wear?


## Method
* A **NOR-flash model** (erase to 0xFF, program only clears bits) with **power loss injected at every erase/program operation** in three torn modes
  (`none`: nothing applied, `half`: first half applied, `garbage`: random partial result).
* A signed image format (SHA-256 + HMAC-SHA256 tag; HMAC stands in for an asymmetric signature so only the standard library is needed).
* Three designs plus three ablations: **D0** in-place single slot; **D1** A/B slots with a one-byte boot flag and a trusting boot (magic only);
  **D2** A/B with two CRC-protected, sequence-numbered metadata records, verification after download and at boot, trial boots and rollback.
* Three scenarios: a **power loss** during a good update; a **corrupt download** (one flipped bit); **bad firmware** (validly signed, crashes at start).
* After each fault the device is powered back on and rebooted until healthy; outcomes: OK old, OK new, **bricked**, **booted an unverified image**, **stuck in a crash loop**.
  Also tested: **double faults** (a second power loss at every operation of the first recovery boot) and **retrying** the update after each fault.

## Results (`results/fault_injection.csv`)
| design | power loss (single faults) | corrupt download | bad firmware |
|---|---|---|---|
| D0 in-place | **bricked at 44 of 45 points** | bricked (even with no power loss) | crash loop, no way back |
| D1 A/B + flag, trusting boot | 0 of 51 bricked | **boots the corrupt image** (no power loss needed) | **crash loop forever** |
| D2 full | 0 of 63 bricked | rejected, stays on old | rolled back to old |

1. **D2 had zero bricks, zero unverified boots and zero crash loops** over 177 single-fault cases and 801 double-fault cases, and the update could be retried successfully after all 63 power-loss faults.
2. **A/B slots alone fix power loss but nothing else** (D1): it never bricks, yet it will run a corrupted image and cannot recover from a firmware that crashes. Verification and rollback are separate requirements.
3. **Ablation (power-loss scenario; 12 post-commit cases, the ones where the new image should survive):** full D2 keeps the new image in 12/12; without the metadata CRC 11/12 (a half-written record triggers one spurious rollback);
   with a single metadata sector only **2/12** (erasing the only record loses the commit); without image verification the device **ran the corrupt image in all 12 post-commit cases** of the corrupt-download scenario. None of these ablations bricked a device in this fault model; their damage is lost updates and unverified code, not bricks.

## Limitations
* A model, not a real flash controller: no wear, no read disturb, no multi-sector erase granularity, no cache, sector size 256 B, image 600 B. Torn behaviour is a three-mode abstraction of what real parts do.
* HMAC replaces a real signature; no anti-rollback counters, no secure-boot ROM, no encryption, no delta updates.
* Exhaustive means "all operations x 3 modes x the scenarios here", not all possible faults. The double-fault study interrupts only the *first recovery boot*.
* D0/D1 boots write nothing to flash, so there is no second fault to inject for them.

## Reproduce
```bash
pip install matplotlib pytest
PYTHONPATH=src python -m pytest -q tests          # 13 passed
python experiments/run_experiments.py && python experiments/make_figures.py
```
MIT licensed.

## References

1. Moran, B., Tschofenig, H., Brown, D. and Meriac, M. (2021). A firmware update architecture for Internet of Things. IETF RFC 9019. https://www.rfc-editor.org/info/rfc9019
2. Moran, B., Tschofenig, H. and Birkholz, H. (2022). A manifest information model for firmware updates in Internet of Things (IoT) devices. IETF RFC 9124. https://www.rfc-editor.org/info/rfc9124
3. MCUboot project, boot loader design documentation (`docs/design.md`): swap, test and confirm upgrade modes and the image trailer. https://github.com/mcu-tools/mcuboot
