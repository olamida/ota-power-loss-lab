import pytest
from otalab.designs import ABLATIONS, D0, D1, D2, D2_noVerify, D2_oneMeta, D2_noCRC
from otalab.flash import Flash, PowerLoss, SECTOR
from otalab.harness import (GOOD_V1, SCENARIOS, clean_run, inject_all, inject_double, make_scenario, provisioned, reboot_loop, run_case)
from otalab.image import build_image, parse


def test_nor_semantics_program_only_clears_bits_and_erase_resets():
    f = Flash()
    f.program(0, b"\xf0"); f.program(0, b"\x3c")
    assert f.read(0, 1) == b"\x30"
    f.erase(0)
    assert f.read(0, 1) == b"\xff"


@pytest.mark.parametrize("mode,expect", [("none", b"\xff\xff\xff\xff"), ("half", b"\x00\x00\xff\xff")])
def test_power_loss_applies_torn_effect_then_raises(mode, expect):
    f = Flash(); f.arm(1, mode)
    f.program(0, b"\x00")                     # op 0 completes
    with pytest.raises(PowerLoss):
        f.program(16, b"\x00\x00\x00\x00") if mode == "half" else f.program(16, b"\x00" * 4)
    if mode == "half":
        assert f.read(16, 4) == expect
    else:
        assert f.read(16, 4) == expect


def test_image_verification_rejects_any_flipped_bit():
    img = bytearray(build_image(2, bytes(range(200))))
    assert parse(bytes(img)) is not None
    for pos in (5, 20, 45, 90, 250):
        bad = bytearray(img); bad[pos] ^= 1
        assert parse(bytes(bad)) is None, pos


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_robust_design_never_bricks_under_any_single_or_double_fault(scenario):
    s = inject_all(D2, scenario)
    assert s.get("BRICKED", 0) == 0 and s.get("BOOTED_UNVERIFIED", 0) == 0 and s.get("STUCK_IN_BAD_IMAGE", 0) == 0
    d = inject_double(D2, scenario)
    assert d.get("BRICKED", 0) == 0 and d.get("BOOTED_UNVERIFIED", 0) == 0 and d["cases"] > 100


def test_in_place_update_bricks_at_almost_every_power_loss_point():
    s = inject_all(D0, "power-loss")
    assert s["BRICKED"] >= 0.9 * s["cases"]


def test_trusting_ab_survives_power_loss_but_runs_corrupt_and_bad_images():
    assert inject_all(D1, "power-loss").get("BRICKED", 0) == 0
    assert inject_all(D1, "corrupt-download")["no_fault:BOOTED_UNVERIFIED"] == 1
    assert inject_all(D1, "bad-firmware")["no_fault:STUCK_IN_BAD_IMAGE"] == 1


def test_update_can_be_retried_after_every_single_fault():
    s = inject_all(D2, "power-loss")
    assert s["retry_ok"] == s["retry_cases"] == s["cases"]


def test_bad_firmware_is_rolled_back_to_previous_version():
    d = D2(); f = provisioned(d); f.arm(None)
    d.update(f, make_scenario("bad-firmware"))
    out, ver, _ = reboot_loop(d, f)
    assert (out, ver) == ("OK_OLD", 1)


def test_ablation_effects_are_visible_but_not_bricking():
    base = inject_all(D2, "power-loss")["OK_NEW"]
    assert inject_all(D2_oneMeta, "power-loss")["OK_NEW"] < base
    nv = inject_all(D2_noVerify, "corrupt-download")
    assert nv["BOOTED_UNVERIFIED"] > 0
    for A in ABLATIONS:
        assert inject_all(A, "power-loss").get("BRICKED", 0) == 0


def test_deterministic():
    assert inject_all(D2, "power-loss") == inject_all(D2, "power-loss")
