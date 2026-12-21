from copy import deepcopy
import hashlib
import json
import sys
import subprocess
import pytest

from experiments.E012.matrix import TRACE, configs, read
from experiments.E012.collect import save
from specsim.forest_plan import normalize, plans
from specsim.online import simulate


def inputs():
    return read(TRACE, "targets"), read(TRACE, "trees")


def test_frozen():
    a,b = inputs()
    assert len(a)==32 and len(b)==384
    assert sum(len(q["edges"]) for r in b for q in r["queries"])==1471


@pytest.mark.parametrize("defect",["root","binding","id","child","rank","u","q","depth","leak",
                                    "accept","mask","low","bool","causal","stop","owner","dup","extra","prob","tie"])
def test_trace(tmp_path,defect):
    from experiments.E012.integer import reference
    a,b=inputs()
    r=b[0]
    t=a[0]
    e=r["queries"][0]["edges"][0]
    if defect=="root": del b[2]
    if defect=="binding": t["binding"]=a[1]["binding"]
    if defect=="id": e["id"]=50277
    if defect=="child":
        # Replace the off-target branch input by the actual target.
        next(x for x in r["queries"][1:] if x["branch"]!=t["tokens"][:1])["branch"]=t["tokens"][:1]
    if defect=="rank": e["rank"]=2
    if defect=="u": e["u"]+=1
    if defect=="q": e["q"]+=1
    if defect=="depth": r["queries"][1]["edges"][0]["q"]=e["q"]
    if defect=="leak": r["queries"][0]["target"]=t["tokens"]
    if defect=="accept": r["accepted"]=1
    if defect=="mask": r["queries"][0]["raw"]=[50304,1]
    if defect=="low":
        next(x for z in b for x in z["queries"] if x["edges"][-1]["q"]==0)["edges"].pop()
    if defect=="bool": e["id"]=True
    if defect=="causal": t["causal"][1]=0
    if defect=="stop": t["stop"]="eos"
    if defect=="owner": r["id"]=a[1]["id"]
    if defect=="dup": b.append(r)
    if defect=="extra": t["steps"][0]["next_id"]=0
    if defect=="prob": e["p"]+=0.001
    if defect=="tie": e["logit"]=-1e5
    save(tmp_path,"targets",a)
    save(tmp_path,"trees",b)
    seals={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.glob("*.gz")}
    (tmp_path/"environment.json").write_text(json.dumps(dict(digests=seals)))
    with pytest.raises(ValueError):
        reference(tmp_path)


@pytest.fixture(scope="module")
def sample():
    _, cfg=next(configs(TRACE,"prob"))
    for tag,args in plans(normalize(json.dumps(cfg))):
        if tag["policy"]=="deadline_tree" and tag["rule"]=="deadline" and tag["model"]=="fixed":
            return tag,args,simulate(**args)


@pytest.mark.parametrize("change",["legal","query","foreign","producer","accept","offset","early","next",
                                  "shape","duration","prefix","bonus","reason","orphan","swap","tokens","retired"])
def test_execution(sample,change):
    from experiments.E012.integer import reference, walk
    tag,args,source=sample
    log=deepcopy(source)
    def events(k):
        return [e for e in log if e["event"]==k]
    d=events("draft_read")[0]
    v=next(e for e in events("start") if e["stage"]=="V")
    if change=="legal":
        pending = [i for i,e in enumerate(log) if e["event"]=="pending" and e["step"]==1 and e["request_id"]==d["request_id"]]
        assert len(pending)==4
        i,j=pending[0],pending[2]
        log[i:j+2]=log[j:j+2]+log[i:j]
    if change=="query": d["snapshot"]["prefix"]="a"
    if change=="foreign": d["nodes"][0]["request_id"]="S01B"
    if change=="producer": d["nodes"][0]["producer"]="old"
    if change=="accept": events("accept")[0]["path"]=d["nodes"][1]["path"]
    if change=="offset": events("target_read")[0]["offset"]=1
    if change=="early": log.insert(v["seq"],log.pop(events("target_read")[0]["seq"]-1))
    if change=="next": events("draft_read")[2]["snapshot"]["prefix"]=""
    if change=="shape": v["inputs"][0]["rows"]+=1
    if change=="duration": v["duration_us"]+=1
    if change=="prefix": events("commit")[0]["prefix"]=""
    if change=="bonus": events("verdict")[0]["extra"]=""
    if change=="reason": events("verdict")[0]["reason"]="invented"
    if change=="orphan": d["nodes"][1]["parent_id"]=None
    if change=="swap":
        a,b=events("pending")[:2]
        i,j=a["seq"]-1,b["seq"]-1
        log[j],log[i]=a,b
    if change=="tokens": events("commit")[0]["tokens"]=[]
    if change=="retired": events("retire")[0]["producer"]="old"
    for i,e in enumerate(log,1):
        e["seq"]=i
    ref=reference(TRACE)
    if change=="legal":
        assert walk(ref,tag,log)==walk(ref,tag,source)
    else:
        with pytest.raises(ValueError):
            walk(ref,tag,log)


def test_pure():
    code="""from experiments.E012.integer import reference
from pathlib import Path
import sys
reference(Path('results/E012/trace'))
assert not any(k in sys.modules for k in ['experiments.E012.codec','experiments.E012.adapter',
'experiments.E012.capture','torch','transformers','specsim.e011','specsim.forest','specsim.engine'])"""
    subprocess.run([sys.executable,"-S","-c",code],check=True)


def test_private(sample):
    tag,args,a=sample
    change=deepcopy(args)
    r=change["requests"][0]
    r["private_target"]="␃"
    b=simulate(**change)
    assert next(x for x,y in zip(a,b) if x!=y)["event"]=="target_read"
    future=deepcopy(args)
    last=future["requests"][-1]
    last.update(arrival_us=70,private_target="␃")
    future["deadlines"][last["id"]]["period_us"]=1
    c=simulate(**future)
    assert [x for x in a if x["t_us"]<11]==[x for x in c if x["t_us"]<11]


def test_eos_integer():
    from experiments.E012.integer import descend
    assert descend([17,0],[],[(17,),(17,0)],2)==([[17],[17,0]],[], "accepted")
    assert descend([17,0],[],[(17,),(17,9)],2)==([[17]],[0],"correction")
    assert descend([17],[],[(17,)],3)==([[17]],[],"target_uncovered")
