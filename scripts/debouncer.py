"""Hold-on-reversal wheel debounce logic, free of Win32 so recorded captures can be replayed through it.

A notch opposite to the current direction is HELD for hold_ms instead of being judged on the spot:
- the original direction resumes while it is held -> it was a bounce: dropped (optionally compensated by
  one extra notch in the original direction, for encoders whose bounce REPLACES a real notch);
- a second notch in the new direction arrives -> deliberate reversal: both are released, in order;
- nothing arrives -> released on timeout, unless it came within window_ms of the last accepted notch
  (an end-of-run bounce with nothing after it).
This catches the bounce on restarting after a pause (2026-12-12 15:41 capture: 281 ms pause, bounce, the
original direction 31 ms later), which a pure time-since-last-notch window lets through.
"""
from dataclasses import dataclass, field

TICK_MASK = 0xFFFFFFFF  # hook tick counts wrap every 49.7 days


@dataclass
class Decision:
    block_current: bool = False
    inject: list[int] = field(default_factory=list)  # directions to inject, in order (+1 up, -1 down)
    start_timer: bool = False
    stop_timer: bool = False


class Debouncer:
    def __init__(self, window_ms: int = 120, hold_ms: int = 80, compensate: bool = False) -> None:
        self.window_ms, self.hold_ms, self.compensate = window_ms, hold_ms, compensate
        self.dir = 0
        self.t = 0
        self.pending: tuple[int, int] | None = None  # (direction, tick)
        self.stats = {"passed": 0, "held": 0, "bounces": 0, "released": 0, "end_bounces": 0, "compensated": 0}

    def notch(self, direction: int, tick: int) -> Decision:
        if self.pending is not None:
            held_dir, _ = self.pending
            self.pending = None
            if direction == self.dir:
                self.stats["bounces"] += 1
                self.stats["passed"] += 1
                self.t = tick
                inject = [direction] if self.compensate else []
                self.stats["compensated"] += len(inject)
                return Decision(inject=inject, stop_timer=True)
            # Current notch is blocked and re-injected after the held one, so the order is preserved.
            self.stats["released"] += 1
            self.stats["passed"] += 1
            self.dir, self.t = direction, tick
            return Decision(block_current=True, inject=[held_dir, direction], stop_timer=True)
        if self.dir and direction != self.dir:
            self.pending = (direction, tick)
            self.stats["held"] += 1
            return Decision(block_current=True, start_timer=True)
        self.dir, self.t = direction, tick
        self.stats["passed"] += 1
        return Decision()

    def timeout(self) -> list[int]:
        if self.pending is None:
            return []
        held_dir, held_t = self.pending
        self.pending = None
        if (held_t - self.t) & TICK_MASK < self.window_ms:
            self.stats["end_bounces"] += 1
            return []
        self.stats["released"] += 1
        self.dir, self.t = held_dir, held_t
        return [held_dir]
