"""Small-tree input oracle for E005 tests. Standard library only, no execution imports."""

from dataclasses import dataclass
from itertools import combinations, product, zip_longest
from os.path import commonprefix

EOS = "␃"


@dataclass(frozen=True)
class Tree:
    rid: str
    root: str
    scores: dict
    cap: int
    goal: int
    phase_cap: int

    def subsets(self):
        """Enumerate by cardinality, including the empty set and legal zero-score edges."""
        for size in range(min(self.cap, len(self.scores) + 1)):
            for paths in combinations(sorted(self.scores), size):
                if all(p[:-1] == self.root or p[:-1] in paths for p in paths):
                    yield paths

    def increments(self, subsets):
        # Scores are path-monotone, with parents preceding equal children lexically.
        # Canonical maxima at consecutive sizes are nested. Recover each increment
        # by set difference without running a greedy frontier algorithm.
        best = {}
        for paths in subsets:
            rank = (-sum(self.scores[p] for p in paths), paths)
            size = len(paths)
            if size not in best or rank < best[size]:
                best[size] = rank
        for size in range(1, len(best)):
            (p,) = set(best[size][1]).difference(best[size-1][1])
            if self.scores[p]:
                yield p


def optima(trees, feasible, room, required):
    """Maximum total mass over the Cartesian product, subject to prior commitments."""
    best, ways, count = None, 0, 0
    for sets in product(*feasible):
        if sum(map(len, sets)) > room:
            continue
        edges = [(i, p) for i, paths in enumerate(sets) for p in paths]
        if not required.issubset(edges):
            continue
        count += 1
        order = sorted((-trees[i].scores[p], i, p) for i, p in edges)
        # Prefer fewer rows among maxima, then arrival and path at equal score.
        rank = (sum(edge[0] for edge in order), len(edges), order)
        if best is None or rank[:2] < best[:2]:
            ways = 1
        elif rank[:2] == best[:2]:
            ways += 1
        if best is None or rank < best:
            best = rank
    assert best is not None
    return [(i, p) for _, i, p in best[2]], count, ways


def decide(trees, budget, policy):
    """Public inputs in arrival order. Returns ordered (request, path, phase) triples."""
    room = budget - len(trees)
    assert room >= 0
    feasible = [list(t.subsets()) for t in trees]
    local = [list(t.increments(s)) for t, s in zip(trees, feasible, strict=True)]
    if policy == "round_robin":
        rr = [(trees[i].rid, p, 2) for row in zip_longest(*local)
              for i, p in enumerate(row) if p is not None]
        return rr[:room]
    assert policy in ("progress", "global")
    first = []
    if policy == "progress":
        for i in sorted(range(len(trees)), key=lambda j: -trees[j].goal):
            t = trees[i]
            need = t.goal
            for p in local[i][:t.phase_cap]:
                if need <= 0 or len(first) == room:
                    break
                first.append((i, p))
                need -= t.scores[p]
    # The second phase can optimize over all supersets of stage-one picks.
    optimum, _, _ = optima(trees, feasible, room, set(first))
    return ([(trees[i].rid, p, 1) for i, p in first]
            + [(trees[i].rid, p, 2) for i, p in optimum if (i, p) not in first])


def published(spec, root):
    """Read the current formal tree or block tape. Gaps never publish a partial block."""
    depth = min(spec["depth"], spec["limit"] - len(root))
    tape = spec["drafts"].get(root)
    if tape is None:
        return {}, len(root)
    if spec["method"] == "block":
        if len(tape) < depth and EOS not in tape:
            return {}, len(root) + len(tape)
        text, eos, _ = tape[:depth].partition(EOS)
        paths = [root + tape[:n] for n in range(1, len(text + eos) + 1)]
    else:
        assert spec["method"] == "tree"
        paths = tape
    scores = dict(spec["scores"].get(root, []))
    assert set(paths) == scores.keys()
    assert all(p.startswith(root) and 1 <= len(p)-len(root) <= depth for p in paths)
    return scores, None


def match(spec, root, selected):
    """Offline longest common prefix across root-to-leaf strings, then one extra token."""
    target, eos, _ = spec["private_target"][:spec["limit"]].partition(EOS)
    target += eos
    assert target.startswith(root)
    parents = {p[:-1] for p in selected}
    leaves = set(selected) - parents
    prefix = max((commonprefix([p, target]) for p in leaves), key=len, default=root)
    matched = [target[:k] for k in range(len(root)+1, len(prefix)+1)]
    assert all(p in selected for p in matched)
    if prefix.endswith(EOS) or len(prefix) == spec["limit"]:
        return matched, "", "accepted"
    token = target[len(prefix):len(prefix)+1]
    if not token:
        return matched, "", "target_uncovered"
    if prefix in parents:
        return matched, token, "correction"
    return matched, token, "bonus" if matched else "ar"


def reference(case, policy):
    """Compute logical checkpoints from inputs alone for the single-batch, D=2 V=5 matrix."""
    specs = {s["id"]: s for s in case["requests"]}
    roots = {r: "" for r in specs}
    stops = {r: (0, "", "limit") for r, s in specs.items() if not s["limit"]}
    drafts, decisions, verdicts, commits, gaps = {}, {}, {}, {}, {}
    duration = 7 + case["x"] + case["y"]
    for step in range(1, 1 + sum(s["limit"] for s in specs.values())):
        # The active set is the first m unfinished requests, regardless of physical slots.
        active = [r for r in specs if r not in stops][:case["m"]]
        if not active:
            break
        now = (step-1)*duration + 2
        trees = []
        for r in active:
            spec = specs[r]
            scores, missing = published(spec, roots[r])
            drafts[step, r] = (now, roots[r], scores)
            if missing is not None:
                gaps[r] = ("draft_uncovered", roots[r], missing)
            trees.append(Tree(r, roots[r], scores, spec["budget"], spec["goal"], spec["phase_cap"]))
        if not gaps:
            picks = decide(trees, case["batch_budget"], policy)
            decisions[step] = picks
            now = step*duration
            for r in active:
                root = roots[r]
                paths = [p for who, p, _ in picks if who == r]
                matched, extra, reason = match(specs[r], root, paths)
                verdicts[step, r] = (now-case["y"], root, matched, extra, reason)
                output = (matched[-1] if matched else root) + extra
                if output != root:
                    commits[step, r] = (now, output, list(output[len(root):]))
                    roots[r] = output
                if reason == "target_uncovered":
                    gaps[r] = (reason, output, len(output))
                elif output.endswith(EOS) or len(output) == specs[r]["limit"]:
                    stops[r] = (now, output, "eos" if output.endswith(EOS) else "limit")
        if gaps:
            for r in specs.keys() - stops.keys():
                reason = gaps[r][0] if r in gaps else "scenario_uncovered"
                stops[r] = (now, roots[r], reason)
            break
    assert stops.keys() == specs.keys()
    return drafts, decisions, verdicts, commits, gaps, stops
