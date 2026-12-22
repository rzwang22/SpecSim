"""Independent audit mutations. Only copies of the first block are modified."""

from copy import deepcopy
import pytest
from experiments.E013.work import save
from experiments.E022.format import ROOT, one, decode, sha
from experiments.E022.protocol import FILE
from experiments.E022.independent import independent


@pytest.mark.parametrize("formal", [False, True])
@pytest.mark.parametrize(
    "bad",
    [
        "ok",
        "newpid",
        "category",
        "table",
        "count",
        "half",
        "clock",
        "den",
        "key",
        "output",
        "stitch",
        "slow",
        "retry",
        "duplicate",
        "swap",
        "wrongrole",
        "unknown",
        "early",
    ],
)
def test_record(tmp_path, bad, formal):
    from experiments.E022.audit import observed
    from experiments.E022.reader import sessions
    from experiments.E022.post import trusted

    # Keep bulky read-only siblings as symlinks. Replace only a private temporary file.
    cpu = tmp_path / "cpu"
    root = (ROOT / "cpu").resolve()
    for path in root.glob("*/*"):
        copy = cpu / path.relative_to(root)
        copy.parent.mkdir(exist_ok=True, parents=True)
        copy.symlink_to(path)
    block = cpu / "s1/22001.gz"
    data = one(block)
    rows = data["runs"]
    q = next(i for i, r in enumerate(rows) if r["arm"] == "Q")
    r = rows[q]
    twin = next(
        y
        for y in rows
        if y["category"] == r["category"]
        and y["arm"] in ("I", "L")
        and y["chosen"] == r["chosen"]
        and y["body"]["rep"] == r["body"]["rep"]
    )
    if bad == "newpid":
        target = cpu / "s1/launch.gz"
        entry = one(target)
        entry["pid"] += 10000000
        target.unlink()
        save(target, [entry])
    if bad == "category":
        pair = next(
            y
            for y in rows
            if y["category"] != r["category"] and y["arm"] == "Q" and y["chosen"] == r["chosen"]
        )
        for k in ("category", "reads"):
            r[k], pair[k] = pair[k], r[k]
    if bad == "table":
        r["table"] = twin["table"]
    if bad == "count":
        r["lookups"] = 2
    if bad == "half":
        rows.pop(-1)
    if bad == "clock":
        r["window"] = twin["window"]
    if bad == "den":
        data["den"] += 1
    if bad == "key":
        r["keys"][0][2] = "0" * 64
    if bad == "output":
        r["body"]["tokens"][r["category"] + "A"][0] += 1
    if bad == "stitch":
        for k in ("window", "body", "elapsed", "forwards", "keys", "entry"):
            r[k] = twin[k]
    if bad == "slow":
        rows.remove(max(rows, key=lambda y: y["elapsed"]))
    if bad == "retry":
        data["attempt"] = 2
    if bad == "duplicate":
        rows[3] = rows[4]
    if bad == "swap":
        rows[1], rows[2] = rows[2], rows[1]
    if bad == "wrongrole":
        r["arm"] = twin["arm"]
    if bad == "unknown":
        r["secret"] = []
    if bad == "early":
        r["entry"] = [0, 0]
    if bad not in ("newpid", "ok"):
        block.unlink()
        save(block, [data])

    def primary():
        if formal:
            trusted(cpu)
        return next(sessions(cpu, independent(), sha(FILE)))[0]["seed"]

    for run in (primary, lambda: next(observed(cpu, formal))[0]["seed"]):
        if bad == "ok" or bad == "newpid" and not formal:
            assert run() == 22001
        else:
            with pytest.raises(ValueError):
                run()


@pytest.mark.parametrize("case", ["ok", "reuse", "wrong_group", "reorder"])
def test_assign(case):
    from experiments.E022.audit import schedule_check

    p = deepcopy(independent())
    x = p[0]["blocks"]
    if case == "reuse":
        x[2]["chosen"] = x[3]["chosen"]
    if case == "wrong_group":
        x[0]["tables"]["Q"] = p[1]["blocks"][0]["tables"]["Q"]
    if case == "reorder":
        x[0]["cal"][0].reverse()
    if case == "ok":
        schedule_check(p)
    else:
        with pytest.raises(ValueError):
            schedule_check(p)


@pytest.mark.parametrize(
    "bad",
    [
        "ok",
        "output",
        "coverage",
        "direction",
        "mix",
        "denominator",
        "G",
        "K",
        "bias",
        "sessions",
        "same",
        "omit",
        "fixed",
        "header",
        "shift",
        "stolen",
        "negative",
        "unit",
    ],
)
def test_decisions(bad):
    from experiments.E022.audit import review

    s = decode((ROOT / "summary.json").read_bytes())
    table = (ROOT / "paired.tsv").read_text()
    if bad == "coverage":
        table = table[: table.rfind("\n", 0, -1) + 1]
    if bad == "direction":
        s["support"] = not s["support"]
    if bad == "mix":
        s["K_D"] = s["J_K"]
    if bad == "denominator":
        s["diff_unit"] = s["J_diff"]
    if bad == "G":
        s["G"] = s["block_best"] if s["G"] != s["block_best"] else "invalid"
    if bad == "K":
        s["K"] = s["D"] if s["K"] != s["D"] else "invalid"
    if bad == "bias":
        s["bias"] = "1/13"
    if bad == "sessions":
        s["sessions"][0] = "1/13"
    if bad == "same":
        s["J_same"] = "1/13"
    if bad == "omit":
        s["omit_flow"]["N02"] = "1/13"
    if bad == "fixed":
        s["fixed"] = []
    if bad == "unit":
        s["directions"]["L/IT"]["n"] = 104
    if bad == "header":
        table = table.replace("Q-H", "H-Q")
    if bad in ("shift", "stolen", "negative"):
        head, *rows = table.splitlines()
        if bad == "stolen":
            rows[3] = rows[4]
        elif bad == "shift":
            rows[0], rows[1] = rows[1], rows[0]
        else:
            cols = rows[0].split("\t")
            cols[6] = "-1"
            rows[0] = "\t".join(cols)
        table = "\n".join([head, *rows]) + "\n"
    if bad == "ok":
        assert len(review(table, s, True)) == 56
    else:
        with pytest.raises(ValueError):
            review(table, s, bad != "output")


@pytest.mark.parametrize(
    "field", ["ok", "N06", "totals", "peak", "changed", "count", "unknown", "good", "both"]
)
def test_harm(field):
    from experiments.E022.audit import harm
    from experiments.E022.format import read

    data = read(ROOT / "requests.gz")
    h = decode((ROOT / "harm.json").read_bytes())
    if field == "N06":
        h["occurrences"]["Q/N06A"]["tiered"]["new"] += 1
    if field == "totals":
        h["occurrences"]["L/all"]["n"] -= 1
    if field == "peak":
        h["occurrences"]["I/diff"]["equal"]["peak"][0] = "-1"
    if field == "changed":
        h["unique"]["I"]["response"][2] += 1
    if field == "count":
        h["occurrences"]["L/same"]["ttft"]["counts"][0] += 1
    if field == "unknown":
        h["extra"] = True
    if field == "good":
        h["occurrences"]["Q/all"]["tiered"]["rescue"] += 1
    if field == "both":
        h["unique"]["L"]["tiered"]["new"] = ["N05X"]
    if field == "ok":
        harm(data, h)
    else:
        with pytest.raises(ValueError):
            harm(data, h)
