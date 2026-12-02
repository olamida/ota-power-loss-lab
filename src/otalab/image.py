"""Signed firmware image: header (magic, version, length, sha256, HMAC-SHA256 tag) + payload.

NOTE: HMAC with a device-held key stands in for an asymmetric signature (Ed25519/ECDSA) so the lab needs
only the Python standard library. The update-safety logic under study does not depend on which is used.
"""
from __future__ import annotations
import hashlib, hmac, struct

KEY = b"lab-device-key"
MAGIC = b"IMG1"
HDR = 4 + 2 + 2 + 32 + 32           # 72 bytes
HDR_PAD = 80


def build_image(version: int, payload: bytes) -> bytes:
    h = hashlib.sha256(payload).digest()
    tag = hmac.new(KEY, h + struct.pack("<H", version), hashlib.sha256).digest()
    return (MAGIC + struct.pack("<HH", version, len(payload)) + h + tag).ljust(HDR_PAD, b"\xff") + payload


def parse(slot_bytes: bytes):
    """Return (version, payload) if the image verifies completely, else None."""
    if len(slot_bytes) < HDR_PAD or slot_bytes[:4] != MAGIC:
        return None
    version, n = struct.unpack("<HH", slot_bytes[4:8])
    if n == 0 or HDR_PAD + n > len(slot_bytes):
        return None
    h, tag = slot_bytes[8:40], slot_bytes[40:72]
    payload = slot_bytes[HDR_PAD:HDR_PAD + n]
    if hashlib.sha256(payload).digest() != h:
        return None
    if not hmac.compare_digest(hmac.new(KEY, h + struct.pack("<H", version), hashlib.sha256).digest(), tag):
        return None
    return version, payload


def magic_only(slot_bytes: bytes):
    """What a trusting bootloader checks: magic and a plausible length (no hash, no tag)."""
    if slot_bytes[:4] != MAGIC:
        return None
    version, n = struct.unpack("<HH", slot_bytes[4:8])
    return (version, slot_bytes[HDR_PAD:HDR_PAD + n]) if 0 < n <= 944 else None


def app_ok(payload: bytes) -> bool:
    """The 'firmware' behaves if its first byte is 0x01 (0x00 = crashes at boot)."""
    return len(payload) > 0 and payload[0] == 0x01
