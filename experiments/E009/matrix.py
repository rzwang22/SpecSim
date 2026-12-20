"""E009-C pre-export anchor checks and real path probes. Run from repository root."""
import json
import gzip
from pathlib import Path
import sys

from experiments.E009.generate import BASE, GROUPS
from experiments.E009.optimal import solve
from experiments.E009.probes import compatibility, force, privacy
from specsim.admission_plan import parse_plan, plans
from specsim.admission_replay import replay
from specsim.online import simulate


def line(record):
    return (json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",",":"))+"\n").encode()


def verify(group, tags, data):
    s, = data["summary"]
    p, rule, model, flow = (tags[k] for k in ("policy","rule","model","flow"))
    rows = {r["request_id"]:r for r in data["requests"]}
    t = s["drain_us"]
    assert s["status"] == "complete"
    if group=="c1" and flow in ("n7t11","n7t12") and rule=="fill":
        if p=="efficiency" and flow=="n7t11":
            expected = {"base":(46,337),"nine":(32,211),"small":(35,238)}
            assert (t,s["system_area_us"]) == expected[model]
        else:
            assert t==dict(ar_single=32,trim=38,efficiency=37)[p]
    if group=="c1" and flow=="n7t11" and p=="efficiency" and rule=="split":
        assert (t,s["system_area_us"])=={"base":(35,198),"nine":(32,211),"small":(35,238)}[model]
        if model=="base":
            assert s["queue_area_us"]==19 and rows["L6"]["ttft_decode_us"]==24
            assert all(r["stop_us"]<46 for r in rows.values())
    if group=="c3" and p!="ar_single":
        if rule=="fill":
            assert t==40
        elif rule=="split":
            assert t == (26 if p=="efficiency" else 40 if flow=="tree-ab" else 42)
    if group=="c4" and p!="ar_single" and rule!="cap":
        late = rows["L"]
        assert (t,late["wait_us"],late["ttft_decode_us"],rows["R0"]["stop_us"]) == {
            "fill":(73,0,35,73),"split":(62,38,43,57),"split_guard":(73,19,54,73)}[rule]
    if group=="c5" and rule=="fill":
        assert t==dict(ar_single=5272,trim=5498,efficiency=5378).get(p,5532)


def scan():
    for group in GROUPS:
        doc = parse_plan((BASE/(group+".json")).read_bytes())
        minima = {}
        if group=="c2":
            minima = {(c["id"],ar):solve(c,ar) for c in doc["cases"] for ar in (True,False)}
        for tags, plan in plans(doc):
            calls = []
            log = simulate(**plan,registrations=calls)
            assert log == simulate(**plan,reverse=True)
            assert calls==[dict(t_us=e["t_us"],stage=e["stage"],work_id=e["work_id"])
                           for e in log if e["event"]=="start"]
            data = replay(log)
            verify(group,tags,data)
            s, = data["summary"]
            decisions = [e for e in log if e["event"]=="decision"]
            proof = {}
            if minima:
                proof = minima[tags["flow"], tags["policy"]=="ar_single"]
                proof = dict(proof, gap_us=s["drain_us"]-proof["minimum"])
                assert proof["gap_us"]>=0
            yield dict(**tags, group=group, drain_us=s["drain_us"], decisions=len(decisions),
                       quotes=sum(len(e["offers"]) for e in decisions),
                       actions=[e["a"] for e in decisions], registrations=len(calls), events=len(log), **proof)


def run(out):
    out.mkdir()
    with (out/"anchors.jsonl").open("xb") as f:
        n = 0
        for line_number, row in enumerate(scan(),1):
            f.write(line(row))
            n = line_number
        assert n==2951
    with gzip.GzipFile(str(out/"forced.jsonl.gz"),"wb",mtime=0) as f:
        for row in force():
            f.write(line(row))
    for name, probe in (("privacy",privacy),("compatibility",compatibility)):
        (out/(name+".jsonl")).write_bytes(b"".join(line(x) for x in probe()))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
