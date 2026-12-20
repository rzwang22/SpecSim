"""Real engine probes. Forced prefix sizes and hindsight never enter the formal plan."""
from copy import deepcopy
from itertools import zip_longest
import json
from pathlib import Path

from experiments.E009.generate import matrix, old
from experiments.E009.optimal import solve
from specsim.admission_plan import parse_plan, plans
from specsim.online import simulate


def runs(group):
    return plans(parse_plan(json.dumps(matrix()[group])))


def force():
    for tag,p in runs("c1"):
        if tag["flow"]!="n7t11" or tag["rule"]!="fill" or tag["policy"]!="efficiency":
            continue
        prefix = None
        for count in (7,6):
            jobs = []
            log = simulate(**dict(p,admission=lambda s: count if s.time==11 else s.u), registrations=jobs)
            row = next(e for e in log if e["event"]=="decision" and e["t_us"]==11)
            before = log[:row["seq"]-1]
            assert prefix is None or prefix == before
            prefix = before
            stops = {e["request_id"]: e["t_us"] for e in log if e["event"]=="stop"}
            total = sum(stops[x["id"]]-x["arrival_us"] for x in p["requests"])
            expected = {"base":(46,337),"nine":(32,211),"small":(35,238)}
            assert (log[-1]["t_us"],total) == (expected[tag["model"]] if count==7 else (35,198))
            assert len(jobs) == (4 if count==7 else 6)
            yield dict(id=tag["model"]+str(count), response_sum=total, events=log, registrations=jobs)
    case = next(c for c in matrix()["c2"]["cases"] if "trim" in c["policies"])
    for tag,p in runs("c2"):
        if tag["flow"]!=case["id"] or tag["rule"]!="fill" or tag["policy"]=="trim":
            continue
        ar = tag["policy"]=="ar_single"
        result = solve(case,ar)
        for label,path in (("optimal", result["path"]), ("slow",[5,8])):
            steps = iter(path)
            jobs = []
            log = simulate(**dict(p,admission=lambda s: next(steps)),registrations=jobs)
            assert list(steps)==[]
            cursor = at = 0
            starts = iter(e for e in log if e["event"]=="start")
            for count in path:
                cohort = p["requests"][cursor:cursor+count]
                at = max(at,cohort[0]["arrival_us"])
                for stage in ("V" if ar else "DV"):
                    e = next(starts)
                    cost = 2 if stage=="D" else 1 + 2*next(b for b in (1,2,4,8,16) if b>=count)
                    assert (e["stage"],e["t_us"],e["duration_us"]) == (stage,at,cost)
                    assert e["members"] == [s["id"] for s in cohort]
                    at += cost
                cursor += count
            assert not list(starts) and cursor==13 and at==log[-1]["t_us"]
            assert (at==result["minimum"]) == (label=="optimal")
            assert [e["tokens"] for e in log if e["event"]=="commit"] == [["z"]]*13
            yield dict(id=tag["policy"]+"-"+label,path=path,events=log,registrations=jobs)


def privacy():
    base = {}
    for tag,p in runs("c3"):
        identity = tag["policy"], tag["rule"], tag["cap"]
        actual = simulate(**p)
        stripped = [{k:v for k,v in row.items() if k!="case_id"} for row in actual]
        if identity not in base:
            base[identity] = stripped
            if tag["policy"]=="ar_single":
                continue
            other = deepcopy(p)
            other["requests"][0].update(drafts={"":[], "a":[], "x":[]}, scores={"":[], "a":[], "x":[]})
            altered = simulate(**other)
            i = next(i for i,(a,b) in enumerate(zip_longest(actual,altered)) if a!=b)
            kind, stage, trace = "draft_read","D",actual
        else:
            i = next(i for i,(a,b) in enumerate(zip_longest(base[identity],stripped)) if a!=b)
            kind, stage, trace = "target_read","V",stripped
        row = trace[i]
        assert row["event"] == kind and row["request_id"]=="A"
        assert any(e["event"]=="release" and e["stage"]==stage and e["work_id"]==row["work_id"]
                   and e["t_us"]==row["t_us"] for e in trace[:i])
        yield dict(**tag, first_difference=kind, seq=row["seq"], t_us=row["t_us"])


def compatibility():
    import gzip
    from specsim.e006 import trials
    from specsim.e008 import parse
    from specsim.admission_replay import replay
    from specsim.flow_replay import TABLES
    from specsim.e002 import write_csv
    from specsim.e001 import encode
    from tempfile import TemporaryDirectory

    for group in ("cases","budgets","mixed","edges","zero"):
        archived = Path("results/E008")/group
        projected, registers, streams = [], [], []
        n = 0
        for p in trials(parse((Path("experiments/E008")/(group+".json")).read_bytes())):
            n += 1
            calls = []
            log = simulate(**p,admission="fill",registrations=calls)
            assert log == simulate(**p,admission="fill",reverse=True)
            streams.extend(log)
            registers.extend(dict(case_id=p["case_id"],seq=i,**r) for i,r in enumerate(calls,1))
            index = 0
            for row in log:
                if row["event"]=="decision":
                    continue
                index += 1
                out = dict(row, seq=index)
                if row["event"]=="scenario":
                    out.pop("admission")
                    out["protocol"] = "online-1"
                projected.append(out)
        for rows,file in ((projected,"events.jsonl"), (registers,"registrations.jsonl")):
            record = b"".join((encode(e)+"\n").encode() for e in rows)
            expected = (gzip.decompress((archived/(file+".gz")).read_bytes())
                        if file=="events.jsonl" else (archived/file).read_bytes())
            assert record==expected, (group,file)
        with TemporaryDirectory() as tmp:
            data = replay(streams)
            for name, fields in TABLES.items():
                filename = name+".csv"
                write_csv(Path(tmp)/filename,data[name],fields)
                assert (Path(tmp)/filename).read_bytes()==(archived/filename).read_bytes(), (group,name)
        yield dict(group=group, trials=n, events=len(projected), registrations=len(registers),
                   decisions=len(streams)-len(projected), equal_tables=len(TABLES), differences=0)
