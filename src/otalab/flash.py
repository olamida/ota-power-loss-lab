"""NOR-flash model with torn operations and power-loss injection.

NOR rules: erase sets a sector to 0xFF; programming can only clear bits (new = old AND data).
A power loss at operation k applies a *torn* effect of that operation (mode), then raises PowerLoss:
  none     the operation had no effect yet
  half     program: first half of the bytes written, rest untouched;  erase: first half erased
  garbage  program: each byte = old AND data AND random mask;  erase: each byte old, 0xFF or random
"""
from __future__ import annotations
import random

SECTOR = 256
N_SECTORS = 10
MODES = ("none", "half", "garbage")


class PowerLoss(Exception):
    pass


class Flash:
    def __init__(self, mem: bytearray | None = None):
        self.mem = bytearray(b"\xff" * (SECTOR * N_SECTORS)) if mem is None else bytearray(mem)
        self.ops = 0
        self.fail_at: int | None = None
        self.mode = "none"

    def arm(self, fail_at: int | None, mode: str = "none"):
        self.ops, self.fail_at, self.mode = 0, fail_at, mode

    def clone(self) -> "Flash":
        f = Flash(self.mem)
        return f

    def read(self, addr: int, n: int) -> bytes:
        return bytes(self.mem[addr:addr + n])

    def _tick(self) -> bool:
        k = self.ops
        self.ops += 1
        return self.fail_at is not None and k == self.fail_at

    def erase(self, sector: int):
        a = sector * SECTOR
        hit = self._tick()
        if hit:
            rng = random.Random(self.ops * 7919 + sector)
            if self.mode == "half":
                self.mem[a:a + SECTOR // 2] = b"\xff" * (SECTOR // 2)
            elif self.mode == "garbage":
                for i in range(SECTOR):
                    r = rng.random()
                    self.mem[a + i] = self.mem[a + i] if r < 0.34 else (0xFF if r < 0.67 else rng.randrange(256))
            raise PowerLoss
        self.mem[a:a + SECTOR] = b"\xff" * SECTOR

    def program(self, addr: int, data: bytes):
        hit = self._tick()
        if hit:
            rng = random.Random(self.ops * 104729 + addr)
            if self.mode == "half":
                n = len(data) // 2
                for i in range(n):
                    self.mem[addr + i] &= data[i]
            elif self.mode == "garbage":
                for i, b in enumerate(data):
                    self.mem[addr + i] &= b & rng.randrange(256)
            raise PowerLoss
        for i, b in enumerate(data):
            self.mem[addr + i] &= b
