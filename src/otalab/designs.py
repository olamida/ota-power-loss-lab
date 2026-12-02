"""Three firmware-update designs. Flash layout (256 B sectors):
   sector 0,1 = metadata, 2-5 = slot A, 6-9 = slot B  (slot size 1024 B).
D0  in-place single slot, verifying boot, no backup
D1  A/B slots + one-byte boot flag; trusting boot (magic only), no rollback
D2  A/B slots + two CRC-protected sequence-numbered metadata records, signed-image verification at boot and
    after download, trial boots with rollback to the previous image
"""
from __future__ import annotations
import struct, zlib
from typing import Optional
from .flash import SECTOR, Flash
from .image import app_ok, build_image, magic_only, parse

SLOT_SECTORS = {0: 2, 1: 6}
SLOT_BYTES = 4 * SECTOR
CHUNK = 64
MAX_TRIES = 2


def slot_addr(slot: int) -> int:
    return SLOT_SECTORS[slot] * SECTOR


def read_slot(flash: Flash, slot: int) -> bytes:
    return flash.read(slot_addr(slot), SLOT_BYTES)


def write_image(flash: Flash, slot: int, image: bytes):
    """Erase the slot, program payload in 64-byte chunks, program the header LAST."""
    for s in range(4):
        flash.erase(SLOT_SECTORS[slot] + s)
    base = slot_addr(slot)
    from .image import HDR_PAD
    for off in range(HDR_PAD, len(image), CHUNK):
        flash.program(base + off, image[off:off + CHUNK])
    flash.program(base, image[:HDR_PAD])


class D0:
    name = "D0 in-place single slot"

    def provision(self, flash, image):
        flash.mem[slot_addr(0):slot_addr(0) + len(image)] = image

    def update(self, flash, image):
        write_image(flash, 0, image)
        return True

    def boot(self, flash) -> Optional[int]:
        return 0 if parse(read_slot(flash, 0)) else None

    def confirm(self, flash, slot):
        pass


class D1:
    name = "D1 A/B + flag, trusting boot"
    FLAG = {0: 0xA1, 1: 0xB2}

    def _active(self, flash):
        return 1 if flash.read(0, 1)[0] == self.FLAG[1] else 0

    def provision(self, flash, image):
        flash.mem[slot_addr(0):slot_addr(0) + len(image)] = image
        flash.mem[0] = self.FLAG[0]

    def update(self, flash, image):
        inactive = 1 - self._active(flash)
        write_image(flash, inactive, image)
        flash.erase(0)
        flash.program(0, bytes([self.FLAG[inactive]]))
        return True

    def boot(self, flash):
        slot = self._active(flash)
        return slot if magic_only(read_slot(flash, slot)) else None

    def confirm(self, flash, slot):
        pass


def _pack(seq, active, state, tries):
    body = struct.pack("<HIBBB", 0xAA55, seq, active, state, tries)
    return (body + struct.pack("<I", zlib.crc32(body))).ljust(16, b"\xff")


def _unpack(raw, use_crc=True):
    if len(raw) < 13:
        return None
    body, crc = raw[:9], struct.unpack("<I", raw[9:13])[0]
    magic, seq, active, state, tries = struct.unpack("<HIBBB", body)
    if magic != 0xAA55 or (use_crc and zlib.crc32(body) != crc) or active > 1 or state > 1:
        return None
    return dict(seq=seq, active=active, state=state, tries=tries)


class D2:
    name = "D2 A/B + redundant CRC metadata + verify + rollback"
    use_crc = True       # ablation switches (see experiments)
    redundant = True
    verify = True

    def _ok(self, flash, slot):
        raw = read_slot(flash, slot)
        return parse(raw) if self.verify else magic_only(raw)

    def _records(self, flash):
        recs = []
        for s in (0, 1):
            r = _unpack(flash.read(s * SECTOR, 16), self.use_crc)
            if r:
                r["sector"] = s
                recs.append(r)
        return recs

    def _best(self, flash):
        recs = self._records(flash)
        return max(recs, key=lambda r: r["seq"]) if recs else None

    def _write(self, flash, best, active, state, tries):
        target = (1 - best["sector"] if best else 0) if self.redundant else 0
        seq = best["seq"] + 1 if best else 1
        flash.erase(target)
        flash.program(target * SECTOR, _pack(seq, active, state, tries))

    def provision(self, flash, image):
        flash.mem[slot_addr(0):slot_addr(0) + len(image)] = image
        flash.mem[0:16] = _pack(1, 0, 0, 0)

    def update(self, flash, image):
        best = self._best(flash)
        inactive = 1 - (best["active"] if best else 0)
        write_image(flash, inactive, image)
        if not self._ok(flash, inactive):
            return False                                     # downloaded image fails verification: do not commit
        self._write(flash, best, inactive, 1, 0)             # TRIAL, tries = 0
        return True

    def _rollback(self, flash, best):
        other = 1 - best["active"]
        if self._ok(flash, other):
            self._write(flash, best, other, 0, 0)
            return other
        return None

    def boot(self, flash):
        best = self._best(flash)
        if best is None:                                      # metadata lost: fall back to any verified image
            for s in (0, 1):
                if self._ok(flash, s):
                    return s
            return None
        a = best["active"]
        if best["state"] == 1:
            if best["tries"] >= MAX_TRIES:
                return self._rollback(flash, best)
            self._write(flash, best, a, 1, best["tries"] + 1)
        if self._ok(flash, a):
            return a
        return self._rollback(flash, self._best(flash))

    def confirm(self, flash, slot):
        best = self._best(flash)
        if best and best["state"] == 1 and best["active"] == slot:
            self._write(flash, best, slot, 0, 0)


class D2_noCRC(D2):
    name = "D2 ablation: no metadata CRC"
    use_crc = False


class D2_oneMeta(D2):
    name = "D2 ablation: single metadata sector"
    redundant = False


class D2_noVerify(D2):
    name = "D2 ablation: no image verification (magic only)"
    verify = False


DESIGNS = (D0, D1, D2)
ABLATIONS = (D2_noCRC, D2_oneMeta, D2_noVerify)
