"""Lossless public tables. Times in simulation ticks unless the column says ns."""

from experiments.E013.work import read


def table(path, fields, rows):
    with path.open("x") as f:
        print(*fields.split(), sep="\t", file=f)
        for r in rows:
            print(*r, sep="\t", file=f)


def summarize(src, out):
    cases = dict(read(src / "cases.gz"))
    pairs = read(src / "pairs.gz")

    def billed():
        for name, (w, s, idle), keys in pairs:
            k = cases[name]
            l = cases[name.replace("-IT-", "-L-")]
            v = [name, k["ticks"], l["ticks"], k["ticks"] - l["ticks"], w, s, idle]
            for stage in ("D1", "V"):
                rows = [r[3:] for r in keys if r[1] == stage]
                v.extend(map(sum, zip(*rows)))
            yield v

    table(out / "net.tsv", "case IT L delta W S idle Di Dl Dcommon Dnet Vi Vl Vcommon Vnet", billed())

    def equivalence():
        for name, x in cases.items():
            if "-S-" not in name:
                continue
            y = cases[name.replace("-S-", "-R+-")]
            yield [
                name,
                x["ticks"],
                x["switches"],
                x["jobs"]["S"],
                x["busy"]["S"],
                x["busy"]["D1"],
                y["busy"]["D1"],
                x["busy"]["V"],
            ]

    table(
        out / "split.tsv",
        "case ticks switches S_jobs S_busy D1_busy folded_D1_busy V_busy",
        equivalence(),
    )


def prediction(src):
    cases = dict(read(src / "cases.gz"))
    for kind, blocks in (("P", [0]), ("R0", range(19001, 19004)), ("R+", range(19001, 19004))):
        for b in blocks:
            for i in range(1, 9):
                yield [
                    kind,
                    b,
                    "N0" + str(i),
                    *[cases[f"N0{i}-{a}-{kind}-{b}-0"]["ticks"] for a in ("A", "L", "IT")],
                ]


def forecast(src, out):
    table(out / "forecast.tsv", "tariff block flow A L IT", prediction(src))
