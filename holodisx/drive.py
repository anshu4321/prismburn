"""Sequential optical writer. Probe, readback and recording share the same transport."""

import ctypes as c
from contextlib import contextmanager
from dataclasses import dataclass
import struct
import time

from . import ROOT
from .encoder import SECTORS

BLOCK = 2048
TRANSFER = 32 * BLOCK
BDR_SRM = 0x41
BD_ROM = 0x40


class SenseError(OSError):
    def __init__(self, op, result, status, response):
        if response[0] & 0x7F in (0x72, 0x73):
            self.key, self.asc, self.ascq = response[1] & 15, response[2], response[3]
        else:
            self.key, self.asc, self.ascq = response[2] & 15, response[12], response[13]
        detail = f"MMC {op:02X} failed, IOKit {result:#x}, status {status:02X}, sense {self.key:02X}/{self.asc:02X}/{self.ascq:02X}"
        if self.asc == 0x3A:
            detail = "No disc in the writer"
        super().__init__(detail)


class Mac:
    def __enter__(self):
        lib = self.lib = c.CDLL(str(ROOT / "bin/libholodisx.dylib"))
        lib.hd_open.argtypes = [c.c_char_p, c.c_size_t]
        lib.hd_close.restype = None
        lib.hd_send.argtypes = [
            c.c_char_p,
            c.c_int,
            c.c_void_p,
            c.c_int,
            c.c_int,
            c.c_uint32,
            c.POINTER(c.c_uint32),
            c.POINTER(c.c_uint8),
            c.c_void_p,
        ]
        error = c.create_string_buffer(256)
        if lib.hd_open(error, len(error)):
            raise OSError(error.value.decode() or "Cannot access the writer")
        return self

    def __exit__(self, *exc):
        self.lib.hd_close()

    def send(self, cdb, read=0, write=None, timeout=30):
        data = c.create_string_buffer(read) if write is None else write
        rc, status, sense = c.c_uint32(), c.c_uint8(), c.create_string_buffer(32)
        n = self.lib.hd_send(
            bytes(cdb),
            len(cdb),
            data,
            len(data),
            write is not None,
            timeout * 1000,
            c.byref(rc),
            c.byref(status),
            sense,
        )
        if n < 0:
            raise SenseError(cdb[0], rc.value, status.value, sense.raw)
        if write is not None and n != len(data):
            raise OSError(f"Short write ({n} bytes). Do not retry this disc.")
        return data.raw[:n] if read else b""


def wait_ready(dev, seconds=20):
    end = time.monotonic() + seconds
    while True:
        try:
            dev.send(bytes(6))
            return
        except SenseError as e:
            if not (e.key == 6 or (e.key == 2 and e.asc == 4)) or time.monotonic() >= end:
                raise
            time.sleep(0.5)


def read_info(dev, op, minimum, allocation=64, track=0):
    cdb = struct.pack(">BBIBHB", op, int(bool(track)), track, 0, allocation, 0)
    data = dev.send(cdb, read=allocation)
    if len(data) < minimum:
        raise OSError(f"Short MMC {op:02X} response")
    if op in (0x51, 0x52) and int.from_bytes(data[:2]) + 2 < minimum:
        raise OSError("Invalid MMC information length")
    return data


def identity(dev):
    info = dev.send([0x12, 0, 0, 0, 36, 0], read=36)
    if len(info) != 36 or info[0] & 31 != 5:
        raise OSError("An optical drive is required")
    return " ".join("".join(chr(b) if 32 <= b < 127 else " " for b in info[8:36]).split())


def require_bdr(dev):
    wait_ready(dev)
    profile = int.from_bytes(read_info(dev, 0x46, 8)[6:8])
    if profile != BDR_SRM:
        raise ValueError(f"Expected sequential BD-R (0041), found profile {profile:04X}")


def require_readback(dev, sectors):
    """The BU40N can present a finalized BD-R as BD-ROM. Only allow reads here."""
    wait_ready(dev)
    profile = int.from_bytes(read_info(dev, 0x46, 8)[6:8])
    if profile not in (BDR_SRM, BD_ROM):
        raise ValueError(f"Expected a recorded Blu-ray disc, found profile {profile:04X}")
    disc = read_info(dev, 0x51, 12)
    if (disc[2] & 0x0F) != 0x0E or disc[6] + (disc[11] << 8) != 1:
        raise ValueError("Readback requires a finalized single-track disc")
    t = read_info(dev, 0x52, 36, 48, 1)
    start, _, _, _, length, last = struct.unpack(">IIIIII", t[8:32])
    if (
        t[2] + (t[32] << 8) != 1
        or t[5] & 0x20
        or t[6] & 0x40
        or start
        or length < sectors
        or (t[7] & 2 and last + 1 < sectors)
    ):
        raise ValueError("Recorded track is damaged or does not cover the image")


@dataclass(frozen=True)
class Layout:
    name: str
    blank: bool
    track: int
    unformatted: bool
    capacity: int
    start: int
    next_lba: int
    free: int
    length: int

    def validate(self):
        if not self.blank or not self.unformatted:
            raise ValueError("A fresh, unformatted blank BD-R is required")
        if self.track != 1 or self.start != 0 or self.next_lba != 0:
            raise ValueError("The first writable address must be track 1, LBA 0")
        if not self.capacity == self.free == self.length == SECTORS:
            raise ValueError(
                f"Unsupported capacity or spare area. Expected {SECTORS:,} sectors, "
                f"reported {self.capacity:,} with {self.free:,} free."
            )


def inspect(dev):
    name = identity(dev)
    require_bdr(dev)
    disc = read_info(dev, 0x51, 12)
    track = disc[6] + (disc[11] << 8)
    if disc[2] & 3 or track != 1:
        raise ValueError("Use a new blank BD-R from the spindle")
    fmt = read_info(dev, 0x23, 12, 256)
    if fmt[3] < 8 or fmt[3] % 8 or 4 + fmt[3] > len(fmt):
        raise ValueError("Invalid format capacity descriptor")
    t = read_info(dev, 0x52, 36, 48, track)
    if t[2] + (t[32] << 8) != track or t[5] & 0x20 or not (t[7] & 1) or t[7] & 2:
        raise ValueError("Track is damaged, recorded, or its writable address is unknown")
    start, nxt, free, _, length = struct.unpack(">IIIII", t[8:28])
    layout = Layout(
        name,
        bool(t[6] & 0x40),
        track,
        (fmt[8] & 3) == 1,
        int.from_bytes(fmt[4:8]),
        start,
        nxt,
        free,
        length,
    )
    layout.validate()
    return layout


@contextmanager
def hold_tray(dev):
    dev.send([0x1E, 0, 0, 0, 1, 0])
    try:
        yield
    except BaseException as primary:
        try:
            dev.send([0x1E, 0, 0, 0, 0, 0])
        except OSError as release:
            raise OSError(f"{primary} Tray release also failed. {release}") from primary
        raise
    else:
        dev.send([0x1E, 0, 0, 0, 0, 0])


def transfer(dev, fh, sectors, writing, progress):
    if not 0 < sectors <= SECTORS or sectors % 32:
        raise ValueError("A whole number of 64 KiB clusters is required")
    fh.seek(0)
    for lba in range(0, sectors, 32):
        buf = fh.read(TRANSFER)
        if len(buf) != TRANSFER:
            raise OSError("Source image was truncated")
        cmd = struct.pack(">BBIBHB", 0x2A if writing else 0x28, 0, lba, 0, 32, 0)
        if writing:
            try:
                dev.send(cmd, write=buf, timeout=180)
            except OSError as e:
                raise OSError(f"Write command failed at LBA {lba:,}–{lba + 31:,}. {e}") from e
        else:
            try:
                result = dev.send(cmd, read=TRANSFER, timeout=90)
            except OSError as e:
                raise OSError(f"Read command failed at LBA {lba:,}–{lba + 31:,}. {e}") from e
            if result != buf:
                raise OSError(f"Readback failed at LBA {lba:,}–{lba + 31:,}")
        if not (lba % 8192) or lba + 32 == sectors:
            progress("Writing" if writing else "Reading back", lba + 32, sectors)


def finish(dev):
    dev.send([0x35, 0, 0, 0, 0, 0, 0, 0, 0, 0], timeout=600)
    wait_ready(dev, 600)

    def closed():
        return (read_info(dev, 0x51, 12)[2] & 3) == 2

    if closed():
        return
    t = read_info(dev, 0x52, 36, 48, 1)
    if (t[7] & 1) or int.from_bytes(t[16:20]):
        dev.send([0x5B, 0, 1, 0, 0, 1, 0, 0, 0, 0], timeout=900)
        wait_ready(dev, 900)
    if not closed():
        dev.send([0x5B, 0, 6, 0, 0, 0, 0, 0, 0, 0], timeout=1800)
        wait_ready(dev, 1800)
    if not closed():
        raise OSError("Drive did not confirm finalization. Do not write again.")


def record(dev, expected, fh, sectors, progress, confirm, *, readback=True):
    """Hold the same exclusive connection and lock the tray across confirmation."""
    with hold_tray(dev):
        if inspect(dev) != expected:
            raise ValueError("The drive or media changed")
        if not confirm(expected, sectors):
            return False
        if inspect(dev) != expected:
            raise ValueError("The drive or media changed")
        # Request 4x BD. Some USB bridges implement only automatic speed.
        print("Blank confirmed. Requesting 4× speed.", flush=True)
        try:
            dev.send([0xBB, 0, 255, 255, 0x46, 0x50, 0, 0, 0, 0, 0, 0])
        except SenseError as e:
            if e.key != 5 or e.asc not in (0x20, 0x24):
                raise
            print("Speed request unsupported. Drive will select the speed.")
        print("Starting sequential write at LBA 0.", flush=True)
        transfer(dev, fh, sectors, True, progress)
        print("\nFlushing and finalizing. Leave the writer connected.")
        finish(dev)
        if readback:
            print("Disc closed. Starting byte-for-byte verification.")
            transfer(dev, fh, sectors, False, progress)
        else:
            print("Disc closed. Skipped byte-for-byte readback.")
    return True
