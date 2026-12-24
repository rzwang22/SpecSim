from functools import cache
import gzip, json
import pytest


@cache
def originals():
    from experiments.E023.legacy import records

    return records(ROOT / "cpu")


from experiments.E023.probe import hide, damage, BAD
from experiments.E022 import entry as old
from experiments.E022.independent import independent
from experiments.E022.format import ROOT


@pytest.mark.parametrize("second", ["N01", "N02"])
def test_caught(second):
    try:
        from experiments.E023 import entry
    except ImportError:
        entry = old
    table = old.Table(independent()[0]["blocks"][0]["tables"]["H"])
    with pytest.raises(ValueError):
        entry.bind("N01", table, lambda: 0, hide(second))


@pytest.mark.parametrize("op", "none wrong first twice good late mismatch".split())
def test_log(op):
    from experiments.E023.entry import bind, Denied, Table

    t = Table({"a": "IT", "b": "IT"})
    held = []

    def pick(tag, read):
        held.append(read)
        if op == "none":
            return "IT"
        if op == "first":
            try:
                read("b")
            except ValueError:
                pass
        x = read("b" if op == "wrong" else tag)
        if op == "twice":
            return hide("a")(tag, read)
        return "L" if op == "mismatch" else x

    if op in ("good", "late"):
        _, r = bind("a", t, lambda: 5, pick)
        assert (r["attempts"], r["lookups"], r["denied"], r["entry"]) == (1, 1, 0, [5, 5])
        with pytest.raises(ValueError):
            held[0]("a")
    else:
        with pytest.raises(Denied) as e:
            bind("a", t, lambda: 5, pick)
        x = e.value.record
        assert x["attempts"] == x["denied"] + x["lookups"]
        if op == "twice":
            assert x["denied"] == x["lookups"] == 1


@pytest.mark.parametrize("op", "ok short null nullplus more invalid crc truncated concat extra".split())
def test_tail(tmp_path, op):
    from experiments.E023.integrity import exact

    f = tmp_path / "matched.gz"
    first = gzip.compress(b"[1]\n")
    if op == "crc":
        first = first[:-8] + bytes([first[-8] ^ 1]) + first[-7:]
    if op == "truncated":
        first = first[:-1]
    if op == "short":
        first = gzip.compress(b"")
    data = first + dict(
        null=gzip.compress(b"null\n"),
        nullplus=gzip.compress(b'null\n{"x":1}\n'),
        more=gzip.compress(b"[]\n"),
        invalid=b"bad",
        concat=BAD,
        extra=gzip.compress(b"\n"),
    ).get(op, b"")
    f.write_bytes(data)
    if op == "ok":
        assert list(exact(f, 1, list)) == [[1]]
    else:
        with pytest.raises(ValueError):
            list(exact(f, 1, list))


@pytest.mark.parametrize("which", ["work", "mirror", "matched"])
def test_eof(tmp_path, which):
    from experiments.E022.audit import sequence

    f = tmp_path / (which + ".gz")
    f.write_bytes(gzip.compress(b'[]\nnull\n{"bogus":1}\n'))
    stream = sequence(f)
    assert next(stream) == []
    try:
        from experiments.E023.integrity import ended
    except ImportError:

        def ended(s):
            return next(s, None) is None

    assert not ended(stream)


@pytest.mark.parametrize("kind", ["bad", "absent"])
def test_broken(tmp_path, kind):
    folder = tmp_path / "input"
    out = tmp_path / "out"
    damage(folder)
    if kind == "absent":
        (folder / "s1/launch.gz").unlink()
    try:
        from experiments.E023.legacy import post
    except ImportError:
        from experiments.E022.post import status as post
    r = post(folder, out)
    assert r["status"] in ("invalid", "missing") and r["path"] == "s1/launch.gz"
    assert json.loads((out / "summary.json").read_text()) == r
    with pytest.raises(FileExistsError):
        post(folder, out)


@pytest.mark.parametrize("op", "ok null late broken".split())
def test_derived(tmp_path, op):
    from experiments.E023.integrity import publish

    def build(out):
        f = out / "x.gz"
        f.write_bytes(BAD if op == "broken" else gzip.compress(b"null\n" if op == "null" else b"[]\n"))
        if op == "late":
            return {"status": "incomparable"}
        return {"status": "complete"}

    def check(folder):
        from experiments.E023.integrity import exact

        list(exact(folder / "x.gz", 1, list))

    out = tmp_path / "out"
    result = publish(out, build, check)
    assert result["status"] == dict(ok="complete", late="incomparable").get(op, "invalid")
    if op in ("broken", "null"):
        assert result["path"] == "x.gz" and result["stage"] == "derived"
        assert list(out.iterdir()) == [out / "summary.json"]


@pytest.mark.parametrize(
    "op", "good duplicate session panel flow mirror role version mapping price missing order".split()
)
def test_binding(op):
    from experiments.E023 import legacy

    data = [dict(row) for row in originals()]
    if op == "duplicate":
        data[:64] = data[64:128]
    elif op == "order":
        data[:2] = data[1::-1]
    elif op == "missing":
        data.pop()
    elif op != "good":
        data[0][op] = True
    if op == "good":
        v = legacy.verdict(data)
        assert str(v["J"]) == "553771701/16" and str(v["G"]) == "1014216731/28"
    else:
        with pytest.raises(ValueError):
            legacy.verdict(data)


def test_blocks():
    try:
        from experiments.E023.legacy import blocks
    except ImportError:
        from experiments.E022.analysis import verdict as blocks
    from experiments.E022.analysis import contrasts
    from fractions import Fraction

    rows = (ROOT / "paired.tsv").read_text().splitlines()[1:]
    x = []
    for sess in independent():
        for p in sess["blocks"]:
            c = {}
            for _ in range(8):
                line = rows.pop(0).split("\t")
                c[line[3]] = dict(zip("ILHQ", map(Fraction, line[6:10])))
            x.append(dict(contrasts(c, p["tables"]), session=sess["session"], b=p["seed"]))
    x[0] = x[1]
    with pytest.raises(ValueError):
        blocks(x, True)
