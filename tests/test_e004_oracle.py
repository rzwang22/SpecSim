"""Offline depth-one reference from request service counts and adjacent batches."""
from collections import deque
from itertools import product

import pytest

from specsim.batches import simulate


EOS = "␃"
TARGETS = ["".join(t) for n in range(4) for t in product("ab" + EOS, repeat=n)]
# Independent draft input covers every short nonterminal root, regardless of target.
DRAFTS = {"".join(t): "aba"[n] for n in range(3) for t in product("ab", repeat=n)}


def chunks(item):
    """Cut AR output at each correction or after a match and its optional bonus."""
    text = item["private_target"][:item["limit"]]
    if EOS in text:
        text = text[:text.index(EOS) + 1]
    pos = 0
    while pos < len(text):
        root = text[:pos]
        match = text[pos] == item["drafts"][root]
        part = text[pos:pos + 1 + int(match)]
        yield root, part, match, text[:pos + len(part)] == text
        pos += len(part)


def services(items, m):
    """Assign visits independently of costs. Flat positions are A0,B0,A1,B1,..."""
    pending = {r["id"]: deque(chunks(r)) for r in items}
    fifo = deque(k for k in pending if pending[k])
    seats = [None] * (2 * m)
    visits, admits = [], []
    side = 0
    while fifo or any(seats):
        while fifo and None in seats:
            j = seats.index(None)
            seats[j] = fifo.popleft()
            admits.append((len(visits), seats[j], "AB"[j % 2], j // 2))
        if not any(seats[side::2]):
            side = 1 - side
        group = {}
        for j in range(side, len(seats), 2):
            rid = seats[j]
            if rid:
                group[rid] = pending[rid].popleft()
                if not pending[rid]:
                    seats[j] = None
        visits.append(("AB"[side], group))
        side = 1 - side
    return visits, admits


def reference(items, m, dual, d, v, x, y, shared):
    visits, admits = services(items, m)
    times = [0]
    work, sync, commits, reads, accepts = [], [], [], [], []
    stops = [(0, r["id"], "", "limit") for r in items if not r["limit"]]
    for i, (batch, group) in enumerate(visits):
        # The D for a visit is charged once, either here or at the preceding V.
        previous = visits[i-1][0] if i else batch
        if not dual or previous == batch:
            draft_at = times[-1]
        else:
            draft_at = sync[-1][2] - (0 if shared else v)
        sent = max(times[-1], draft_at + d)
        done = sent + x + v
        returned = done + y
        other_done = None
        if dual and i+1 < len(visits) and visits[i+1][0] != batch:
            other_done = done + d - (0 if shared else v)
        visible = max(returned, other_done or 0)
        times.append(visible)
        sync.append((batch, visible, done, returned, other_done))
        for stage, begin, duration in (("D", draft_at, d), ("X", sent, x),
                                       ("V", sent + x, v), ("Y", done, y)):
            if duration:
                work.append((stage, batch, tuple(group), begin, duration, begin + duration))
        for rid, (root, part, match, last) in group.items():
            commits.append((visible, rid, root, part))
            reads.extend((done, rid, len(root)+offset, token) for offset, token in enumerate(part))
            if match:
                accepts.append((visible, rid, root + part[0]))
            if last:
                stops.append((visible, rid, root + part, "eos" if part.endswith(EOS) else "limit"))
    admissions = [(times[i], rid, b, slot) for i, rid, b, slot in admits]
    return admissions, sync, commits, reads, accepts, stops, sorted(work)


@pytest.mark.parametrize("m", [1, 2])
@pytest.mark.parametrize("mode", ["serial", "dual"])
@pytest.mark.parametrize("d,v,x,y,shared", [
    (1, 4, 0, 0, False), (6, 2, 1, 2, False), (2, 2, 2, 0, False),
    (4, 3, 0, 1, False), (2, 3, 1, 1, True),
])
def test_short_serving_sequences(m, mode, d, v, x, y, shared):
    for target in TARGETS:
        items = [dict(id=f"r{i}", private_target=t, drafts=DRAFTS, limit=limit)
                 for i, (t, limit) in enumerate([(target, len(target)), ("baa", 3),
                                                 ("a␃b", 3), ("bba", 1), ("ab", 2)])]
        expected = reference(items, m, mode == "dual", d, v, x, y, shared)
        events = simulate(items, m=m, mode=mode, d=d, v=v, x=x, y=y, shared=shared, reverse=True)

        def rows(kind, *fields):
            return [tuple(e[f] for f in fields) for e in events if e["event"] == kind]

        admissions, sync, commits, reads, accepts, stops, work = expected
        assert rows("admit", "t_us", "request_id", "batch", "slot") == admissions, target
        assert rows("sync", "target", "t_us", "v_done_us", "y_done_us", "d_ready_us") == sync, target
        assert [(t, rid, root, "".join(part)) for t, rid, root, part in
                rows("commit", "t_us", "request_id", "branch_id", "tokens")] == commits, target
        assert rows("target_read", "t_us", "request_id", "offset", "token") == reads, target
        assert rows("accept", "t_us", "request_id", "path") == accepts, target
        assert rows("stop", "t_us", "request_id", "prefix", "reason") == stops, target
        release = dict(rows("release", "work_id", "t_us"))
        assert len(release) == len(work) == len(rows("release", "work_id")), target
        assert sorted((e["stage"], e["batch_id"], tuple(e["members"]), e["t_us"],
                       e["duration_us"], release[e["work_id"]])
                      for e in events if e["event"] == "start") == work, target
        assert rows("end", "t_us", "covered") == [(sync[-1][1], True)], target
