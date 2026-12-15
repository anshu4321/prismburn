from io import BytesIO
from types import SimpleNamespace
from contextlib import nullcontext
import hashlib
import json
import struct
import pytest
from holodisx.drive import TRANSFER, SECTORS, inspect, record, require_readback, transfer
from holodisx.encoder import check_report, FIRST_PSN
from holodisx.record import folder_for


class FakeWriter:
    """Model the commands for a blank sequential disc, including finalization."""

    def __init__(self, **changes):
        self.medium = SimpleNamespace(
            profile=0x41,
            status=0,
            track=1,
            fmt=1,
            capacity=SECTORS,
            free=SECTORS,
            start=0,
            nxt=0,
            length=SECTORS,
            last=SECTORS - 1,
            flags=1,
            trackflags=0x40,
        )
        vars(self.medium).update(changes)
        self.ops = []
        self.disc = bytearray()
        self.locked = False
        self.damage = False

    def send(self, cdb, read=0, write=None, timeout=30):
        m = self.medium
        cmd = bytes(cdb)
        op = cmd[0]
        self.ops.append(op)
        out = bytearray(read)
        if op == 0x12:
            out[0] = 5
            out[8:16] = b"TEST    "
        elif op == 0x46:
            out[6:8] = m.profile.to_bytes(2)
        elif op == 0x51:
            out[1], out[2], out[6] = 32, m.status, m.track
        elif op == 0x23:
            out[3] = 8
            out[4:8] = m.capacity.to_bytes(4)
            out[8] = m.fmt
        elif op == 0x52:
            assert cmd[1] == 1 and int.from_bytes(cmd[2:6]) == 1
            out[1], out[2], out[6], out[7] = 46, m.track, m.trackflags, m.flags
            out[8:28] = struct.pack(">IIIII", m.start, m.nxt, m.free, 32, m.length)
            out[28:32] = m.last.to_bytes(4)
        elif op == 0x1E:
            self.locked = bool(cmd[4])
        elif op == 0x2A:
            assert self.locked and not m.status and len(write) == TRANSFER
            assert int.from_bytes(cmd[7:9]) == 32
            assert int.from_bytes(cmd[2:6]) * 2048 == len(self.disc)
            self.disc.extend(write)
        elif op == 0x5B:
            assert self.locked
            if cmd[2] == 1:
                assert cmd[5] == 1
                m.status = 1
            else:
                assert cmd[2] == 6 and m.status == 1
                m.status = 2
        elif op == 0x28:
            assert m.status == 2
            pos = int.from_bytes(cmd[2:6]) * 2048
            return bytes(self.disc[pos : pos + read]) if not self.damage else b"bad"
        else:
            assert op in (0, 0x35, 0xBB)
        return bytes(out)


def attempt(dev, consent=True, data=None):
    before = len(dev.ops)
    snap = inspect(dev)
    assert set(dev.ops[before:]) <= {0, 0x12, 0x23, 0x46, 0x51, 0x52}
    src = data if data is not None else b"a" * TRANSFER + b"b" * TRANSFER
    return record(dev, snap, BytesIO(src), 64, lambda *x: None, lambda *_: consent)


@pytest.mark.parametrize(
    "changes",
    [
        {"profile": 0x43},
        {"profile": 0x42},
        {"profile": 0x40},
        {"profile": 0x11},
        {"status": 2},
        {"track": 2},
        {"fmt": 2},
        {"capacity": 11826176},
        {"start": 32},
        {"nxt": 32},
        {"free": 32},
        {"length": 0},
        {"flags": 0},
        {"flags": 3},
        {"trackflags": 0},
    ],
)
def test_reject_wrong_media(changes):
    dev = FakeWriter(**changes)
    with pytest.raises(ValueError):
        attempt(dev)
    assert 0x2A not in dev.ops


def test_confirm_and_readback():
    dev = FakeWriter()
    assert attempt(dev)
    assert dev.disc == b"a" * TRANSFER + b"b" * TRANSFER
    assert not dev.locked
    assert dev.ops.count(0x28) == dev.ops.count(0x2A) == 2


@pytest.mark.parametrize("flags,answers,verify,confirm", [
    ([], [""], True, True),
    ([], ["mistake", "Yes"], True, True),
    ([], ["N"], False, True),
    ([], ["no"], False, False),
    ([], ["y"], True, False),
    (["--skip-readback"], [], False, True),
    (["--readback"], [], True, True),
])
def test_burn_readback_choice(monkeypatch, tmp_path, flags, answers, verify, confirm):
    from holodisx import record as cli

    dev = FakeWriter()
    image = b"a" * TRANSFER + b"b" * TRANSFER
    (tmp_path / "disc.img").write_bytes(image)
    sha = hashlib.sha256(image).hexdigest()
    manifest = dict(sectors=64, bytes=len(image), sha256=sha, request=dict(kind="art"))
    monkeypatch.setattr(cli, "folder_for", lambda _: tmp_path)
    monkeypatch.setattr(cli, "checked_manifest", lambda _: manifest)
    monkeypatch.setattr(cli, "Mac", lambda: nullcontext(dev))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(cli.sys, "argv", ["record", "burn", "test", *flags])
    replies = list(answers)
    def answer(prompt):
        if replies:
            assert "[Y/n]" in prompt and 0x2A not in dev.ops
            return replies.pop(0)
        assert "Type BURN " in prompt and 0x2A not in dev.ops
        return "BURN " + sha[:6] if confirm else ""
    monkeypatch.setattr("builtins.input", answer)
    assert cli.main() == 0 and not replies
    if not confirm:
        assert not dev.disc and not dev.locked and not list(tmp_path.glob("*.json"))
        return
    assert dev.disc == image and not dev.locked
    assert dev.medium.status == 2 and 0x35 in dev.ops
    if verify:
        assert dev.ops.count(0x28) == 2 and not list(tmp_path.glob("burn-*.json"))
        report = json.loads(next(tmp_path.glob("readback-*.json")).read_text())
        assert report["verified"] and report["sha256"] == sha
        return
    assert 0x28 not in dev.ops
    assert not list(tmp_path.glob("readback-*.json"))
    report = json.loads(next(tmp_path.glob("burn-*.json")).read_text())
    assert report["imageSha256"] == sha and report["readback"] == "skipped"
    assert report["finalized"] and "verified" not in report
    with pytest.raises(ValueError):
        cli.perform("readback", "test", skip_readback=True)


@pytest.mark.parametrize("args", [
    ["check", "test", "--skip-readback"],
    ["readback", "test", "--readback"],
    ["burn", "test", "--skip-readback", "--readback"],
])
def test_reject_invalid_readback_flags(monkeypatch, args):
    from holodisx import record as cli
    monkeypatch.setattr(cli.sys, "argv", ["record", *args])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 2


def test_no_readback_still_requires_closure(monkeypatch):
    dev = FakeWriter()
    def fail(_):
        raise OSError("Finalization failed")
    monkeypatch.setattr("holodisx.drive.finish", fail)
    with pytest.raises(OSError, match="Finalization failed"):
        record(dev, inspect(dev), BytesIO(bytes(TRANSFER)), 32,
               lambda *_: None, lambda *_: True, readback=False)
    assert not dev.locked and 0x28 not in dev.ops


@pytest.mark.parametrize("profile", [0x40, 0x41])
def test_finalized_read_only(profile):
    dev = FakeWriter(profile=profile, status=0x0E, flags=2, trackflags=0xA1, free=0)
    require_readback(dev, SECTORS)
    with pytest.raises(ValueError):
        inspect(dev)
    assert set(dev.ops) <= {0, 0x12, 0x46, 0x51, 0x52}


@pytest.mark.parametrize("changes", [
    {"status": 1}, {"profile": 0x43}, {"track": 2}, {"start": 32},
    {"last": SECTORS - 2}, {"length": 32}, {"trackflags": 0x40},
])
def test_reject_incomplete_readback(changes):
    dev = FakeWriter(profile=0x40, status=0x0E, flags=2, trackflags=0xA1, free=0)
    vars(dev.medium).update(changes)
    with pytest.raises(ValueError):
        require_readback(dev, SECTORS)
    assert set(dev.ops) <= {0, 0x46, 0x51, 0x52}


def test_cancel_and_failure():
    dev = FakeWriter()
    assert not attempt(dev, False)
    assert 0x2A not in dev.ops and not dev.locked
    with pytest.raises(OSError, match="truncated"):
        attempt(dev, data=b"oops")
    assert not dev.locked and not dev.disc
    dev.damage = True
    with pytest.raises(OSError, match="Readback failed"):
        attempt(dev)
    assert not dev.locked


def test_swapped_media():
    dev = FakeWriter()
    layout = inspect(dev)

    def replace(*_):
        dev.medium.nxt = 2000
        return True

    with pytest.raises(ValueError):
        record(dev, layout, BytesIO(), 32, None, replace)
    assert 0x2A not in dev.ops and not dev.locked


def test_bad_transfer():
    for n in (0, 1, 33, -1, SECTORS + 32):
        with pytest.raises(ValueError):
            transfer(FakeWriter(), BytesIO(), n, True, None)


def test_failed_read_reports_range():
    class DroppedRead(FakeWriter):
        def send(self, cdb, **kwargs):
            assert cdb[0] == 0x28
            if int.from_bytes(cdb[2:6]) == 32:
                raise OSError("delivery failure")
            return bytes(TRANSFER)

    with pytest.raises(OSError, match="LBA 32–63.*delivery failure"):
        transfer(DroppedRead(), BytesIO(bytes(TRANSFER * 2)), 64, False, lambda *_: None)


def test_failed_write_preserves_error_on_disconnect():
    class Disconnected(FakeWriter):
        def send(self, cdb, **kwargs):
            if cdb[0] == 0x2A:
                raise OSError("write timeout")
            if cdb[0] == 0x1E and not cdb[4]:
                raise OSError("release failed")
            return super().send(cdb, **kwargs)

    dev = Disconnected()
    with pytest.raises(OSError, match="LBA 0–31.*write timeout.*release failed"):
        attempt(dev)
    assert not dev.disc and 0x5B not in dev.ops


def test_simulation_gates():
    job = dict(clusters=1, lba0_psn=FIRST_PSN, first_cluster=0)
    gen = dict(clusters=1, bridge_failures=0, tail_mismatch=0)
    report = dict(
        clusters=1,
        chain_breaks=0,
        variant_clusters=1,
        variant_diff_bits=[0] * 16,
        patterns=[dict(frames=1)],
    )
    check_report(job, gen, report, 65536)
    for j, g, r, n in [
        (job, gen, report, 100),
        (job, gen, dict(report, chain_breaks=1), 65536),
        (dict(job, first_cluster=1), gen, report, 65536),
        (job, gen, dict(report, variant_diff_bits=[1] * 16), 65536),
        (job, dict(gen, bridge_failures=1), report, 65536),
    ]:
        with pytest.raises(ValueError):
            check_report(j, g, r, n)


def test_paths():
    for name in ("", "..", "/tmp", "a/b", "x\n", "../x", "a;date"):
        with pytest.raises(ValueError):
            folder_for(name)
