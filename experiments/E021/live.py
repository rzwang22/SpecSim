"""External CPU measurement. E020 owns FIFO, drafting, selection and greedy execution."""

from dataclasses import dataclass, field
from time import perf_counter_ns
import time
from experiments.E020.wall import flow
from experiments.E013.backend import forward_timer
from .route import enter


@dataclass
class Timers:
    wall: object = perf_counter_ns
    thread: object = getattr(time, "thread_time_ns", None)
    process: object = getattr(time, "process_time_ns", None)
    windows: list = field(default_factory=list)

    def open(self):
        return [
            self.wall(),
            self.thread() if self.thread else None,
            self.process() if self.process else None,
        ]

    def close(self, start):
        return start + [
            self.process() if self.process else None,
            self.thread() if self.thread else None,
            self.wall(),
        ]

    def finish(self, start):
        v = self.close(start)
        self.windows.append(v)
        return v[-1]

    def profile(self):
        spec = {}
        for k in ("perf_counter", "thread_time", "process_time"):
            if getattr(time, k + "_ns", None):
                z = time.get_clock_info(k)
                spec[k] = dict(monotonic=z.monotonic, resolution=z.resolution, adjustable=z.adjustable)
            else:
                spec[k] = None
        return dict(clocks=spec, empty=[self.close(self.open()) for _ in range(128)])


def execute(content, arm, rep, category, den, ids, call, router, timers):
    # Hand the measured origin to the existing executor, then read the live wall clock.
    used = False

    def clock():
        nonlocal used
        if used:
            return timers.wall()
        used = True
        return opened[0]

    timers.windows = []
    context = forward_timer.set(timers)
    try:
        opened = timers.open()
        t = timers.wall()
        chosen = enter(arm, category, router)
        u = timers.wall()
        body = flow(content, chosen, rep, den, ids, call, clock)
        window = timers.close(opened)
    finally:
        forward_timer.reset(context)
    return dict(
        arm=arm,
        category=category,
        entry=[t, u],
        lookups=int(arm == "H"),
        chosen=chosen,
        body=body,
        window=window,
        forwards=timers.windows,
    )
