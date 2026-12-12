"""Replay recorded wheel captures (03 logger CSV) and synthetic cases through Debouncer.

Usage: replay_debouncer.py [capture.csv ...]   (default: every data/wheel-*.csv)
Prints, per capture, the input direction string, the output string and the stats. Exit 1 if a synthetic case fails.
"""
import csv
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from debouncer import Debouncer  # noqa: E402


def run(events: list[tuple[int, int]], **kw) -> tuple[list[int], dict]:
    """events: (direction, tick_ms). The hold timer is simulated on the event ticks."""
    deb = Debouncer(**kw)
    out: list[int] = []
    for direction, tick in events:
        if deb.pending is not None and (tick - deb.pending[1]) >= deb.hold_ms:
            out += deb.timeout()
        d = deb.notch(direction, tick)
        if not d.block_current:
            out.append(direction)
        out += d.inject
    out += deb.timeout()
    return out, deb.stats


def fmt(dirs: list[int]) -> str:
    return "".join("U" if d > 0 else "D" for d in dirs)


def synthetic() -> bool:
    cases = [
        # name, events, kwargs, expected output
        ("mid-run bounce dropped", [(-1, 0), (-1, 40), (1, 80), (-1, 120), (-1, 160)], {}, "DDDD"),
        ("restart-after-pause bounce dropped", [(-1, 0), (1, 281), (-1, 312), (-1, 328)], {}, "DDD"),
        ("compensation adds the eaten notch", [(-1, 0), (-1, 40), (1, 80), (-1, 120)], {"compensate": True}, "DDDD"),
        ("deliberate reversal, continuous", [(-1, 0), (-1, 40), (1, 400), (1, 440), (1, 480)], {}, "DDUUU"),
        ("deliberate single notch after pause", [(-1, 0), (1, 400)], {}, "DU"),
        ("end-of-run bounce dropped", [(-1, 0), (-1, 40), (1, 90)], {}, "DD"),
        ("tick wrap", [(-1, 0xFFFFFFF0), (1, 0x40), (-1, 0x60)], {}, "DD"),
    ]
    ok = True
    for name, events, kw, expected in cases:
        got = fmt(run(events, **kw)[0])
        status = "ok  " if got == expected else "FAIL"
        ok &= got == expected
        print(f"{status} {name}: {got} (expected {expected})")
    return ok


def main() -> int:
    ok = synthetic()
    root = pathlib.Path(__file__).resolve().parent.parent
    files = [pathlib.Path(a) for a in sys.argv[1:]] or sorted((root / "data").glob("wheel-*.csv"))
    for f in files:
        with open(f, newline="", encoding="utf-8") as fh:
            rows = [r for r in csv.DictReader(fh) if r.get("axis") == "v"]
        events = [(1 if int(r["delta"]) > 0 else -1, int(r["tick_ms"])) for r in rows]
        if not events:
            continue
        out, stats = run(events)
        print(f"\n== {f.name}: {len(events)} in -> {len(out)} out")
        print(f"   in : {fmt([d for d, _ in events])}")
        print(f"   out: {fmt(out)}")
        print(f"   {stats}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
