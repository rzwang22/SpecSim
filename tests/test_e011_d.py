import csv
from copy import deepcopy
import json
import subprocess
import sys
import pytest
from experiments.E011.generate import matrix
from experiments.E011.probe import doc as gap
from test_e010_d import blocks, reseal
from test_e009_d import csvrows, seal


def sample(name="shift", full=False):
    c = next(x for x in matrix()["cases"] if x["id"] == name)
    if not full:
        c.update(
            rules=["fill"],
            fixed=[],
            policies=["deadline_tree"],
            objectives={"base": next(iter(c["objectives"].values()))},
        )
    return dict(version=4, cases=[c])


def prepare(tmp, data):
    from specsim.e011 import run

    path, out = tmp / "cfg.json", tmp / "trial"
    path.write_text(json.dumps(data))
    run(path, out)
    return path, out


def both(tmp, path, out):
    from specsim.e011 import rebuild
    from experiments.E011.check import check

    check(path, out)
    dest = tmp / "replayed"
    rebuild(out / "events.jsonl", dest)
    tables = list(dest.glob("*.csv"))
    assert len(tables) == 19
    for p in tables:
        assert p.read_bytes() == (out / p.name).read_bytes()


def test_prior():
    assert sample()["cases"][0]["budgets"] == [3]


@pytest.mark.parametrize("name", ["joint", "shift", "wrong", "fork", "sib", "gain", "none", "long"])
def test_public(tmp_path, name):
    cfg, out = prepare(tmp_path, sample(name, True))
    both(tmp_path, cfg, out)
    if name == "joint":
        r = csvrows(out, "interaction")[0]
        assert int(r["I"]) == 2 and json.loads(r["rescued"]) == ["A", "B"]
        assert len([x for x in csvrows(out, "runs") if x["policy"] == "ar_single"]) == 6
    if name == "shift":
        p = [
            x
            for x in csvrows(out, "pairs")
            if x["case_id"].endswith("deadline_tree-B3#base@fill")
            and x["reference_id"].endswith("tree_guard-B3#base@fill")
        ]
        assert len(p) == 1 and json.loads(p[0]["rescued"]) == ["B"]


def bad(tmp, path, out, groups):
    from specsim.e011 import rebuild
    from experiments.E011.check import check

    reseal(out, groups)
    with pytest.raises(ValueError):
        check(path, out)
    with pytest.raises(ValueError):
        rebuild(out / "events.jsonl", tmp / "again")


@pytest.mark.parametrize(
    "key",
    [
        "premature",
        "future",
        "offset",
        "strict",
        "horizon",
        "history",
        "orphan",
        "owner",
        "stale",
        "substitute",
        "cap",
        "charge",
        "frozen",
        "frame",
        "allocation",
        "rate",
        "work",
        "rank",
        "member",
        "repeat",
        "lower",
        "bool",
        "producer",
        "disclose",
        "hidden",
    ],
)
def test_resealed(tmp_path, key):
    cfg, out = prepare(tmp_path, sample("fork"))
    groups = blocks(out)
    log = groups[-1]

    def find(k):
        return [e for e in log if e["event"] == k]

    event = find("select")[0]
    a = event["analysis"]
    p = event["picks"]
    best = a["choices"][-1]
    if key == "premature":
        log.insert(find("draft_read")[0]["seq"] - 1, log.pop(event["seq"] - 1))
    elif key == "future":
        find("decision")[0]["period_us"] = 123
    elif key == "offset":
        best["W"] += 890
    elif key == "strict":
        best["M"] = 1
    elif key == "horizon":
        a["H0"] += 1
    elif key == "history":
        find("select")[1]["analysis"]["members"][0]["h"] = False
    elif key == "orphan":
        p.pop(0)
    elif key == "owner":
        p[0]["request_id"] = "B"
    elif key == "stale":
        p[0]["producer"] = "0.A.D"
    elif key == "substitute":
        alt = next(x for x in find("pending") if x["path"] == "ax")
        p[2].update(path="ax", node_id=alt["node_id"], score=400)
        best["ids"][2] = ["A", "ax"]
    elif key == "cap":
        event["allocations"][0]["cap"] = 3
    elif key == "charge":
        find("start")[1]["duration_us"] *= 2
    elif key == "frozen":
        find("start")[1]["execution"]["L"] = 2
    elif key == "frame":
        a["t_D"] -= 1
    elif key == "allocation":
        best["rows"] = [3, 3]
    elif key == "rate":
        best["N"] += 1
    elif key == "work":
        find("start")[1]["inputs"][0]["rows"] = 1
    elif key == "rank":
        a["members"][0]["rank"] = True
    elif key == "member":
        a["members"].pop()
    elif key == "repeat":
        p.append(p[0])
    elif key == "lower":
        a["g"] += 1
    elif key == "bool":
        a["choices"][0]["k"] = False
    elif key == "producer":
        event["producer"] = "0.A.D"
    elif key == "disclose":
        event["analysis"]["target"] = "abcd"
    elif key == "hidden":
        find("arrival")[0]["closed"] = True
    bad(tmp_path, cfg, out, groups)


@pytest.mark.parametrize(
    "name,col",
    [
        ("pairs", "reference_id"),
        ("pairs", "rescued"),
        ("pairs", "delta_passed"),
        ("interaction", "I"),
        ("runs", "passed"),
        ("fixed", "best_pass"),
        ("frontier", "W"),
        ("cut_summary", "unresolved"),
        ("slo", "eligible"),
        ("slo_tokens", "deadline_us"),
        ("works", "duration_us"),
        ("candidates", "accepted"),
    ],
)
def test_tables(tmp_path, name, col):
    from experiments.E011.check import check

    cfg, out = prepare(tmp_path, sample("joint", True))
    rows = csvrows(out, name)
    assert col in rows[0]
    rows[0][col] = rows[-1]["case_id"] if col == "reference_id" else "altered"
    with (out / (name + ".csv")).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    seal(out, name + ".csv")
    with pytest.raises(ValueError):
        check(cfg, out)


@pytest.mark.parametrize("f,n", [(1, 2), (5, 0), (6, 0)])
def test_cut(tmp_path, f, n):
    data = gap(f)
    data["version"] = 4
    data["cases"][0].update(fixed=[], policies=["deadline_tree"])
    cfg, out = prepare(tmp_path, data)
    both(tmp_path, cfg, out)
    assert int(csvrows(out, "cut_summary")[0]["known_miss_at_cutoff"]) == n
    assert all(not x["passed"] for x in csvrows(out, "runs"))
    assert not any(int(r["valid_n"]) for r in csvrows(out, "pairs"))


@pytest.mark.parametrize("change", ["siblings", "tie", "arrival"])
def test_invisible(tmp_path, change):
    data = sample("sib")
    c = data["cases"][0]
    who = c["requests"][0]
    if change == "tie":
        c["budgets"] = [3]
        c["requests"][1]["scores"][""][0][1] = 950
        c["objectives"]["base"]["A"]["period_us"] = 100
    if change == "arrival":
        q = dict(deepcopy(who), id="Q", arrival_us=30)
        c["requests"].append(q)
        c["objectives"]["base"]["Q"] = dict(c["objectives"]["base"]["A"])
    cfg, out = prepare(tmp_path, data)
    both(tmp_path, cfg, out)
    if change == "siblings":
        who["drafts"][""].reverse()
        who["scores"][""].reverse()
    elif change == "tie":
        assert (
            next(e for e in blocks(out)[-1] if e["event"] == "select")["picks"][0]["request_id"] == "A"
        )
        return
    else:
        q["arrival_us"] = 42
        c["objectives"]["base"]["Q"]["first_budget_us"] = 1
    other = tmp_path / "other"
    other.mkdir()
    cfg2, out2 = prepare(other, data)
    both(other, cfg2, out2)
    for xs, ys in zip(blocks(out), blocks(out2)):
        if change == "siblings":
            assert xs == ys
        else:
            assert [x for x in xs if x["t_us"] < 30] == [y for y in ys if y["t_us"] < 30]


def test_imports(tmp_path):
    cfg, out = prepare(tmp_path, sample("fork"))
    for code in [
        """from specsim.e011 import rebuild
rebuild(out/'events.jsonl',out.parent/'again')
assert 'experiments.E011.subsets' not in sys.modules""",
        """from experiments.E011.check import check
check(cfg,out)
assert not set(sys.modules).intersection(('specsim.forest_replay','specsim.service','specsim.service_analysis','specsim.e011'))""",
    ]:
        subprocess.run(
            [
                sys.executable,
                "-S",
                "-c",
                """import sys
from pathlib import Path
cfg,out=map(Path,sys.argv[1:])
"""
                + code
                + """
assert not set(sys.modules).intersection(('specsim.engine','specsim.online','specsim.forest','specsim.admission',
    'specsim.policies','specsim.forest_plan','specsim.prefix','simpy'))
""",
                str(cfg),
                str(out),
            ],
            check=True,
        )
