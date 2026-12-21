from copy import deepcopy
import json
import pytest
from experiments.E013.work import DATA,read


@pytest.mark.parametrize("defect",["clean","unit","train","collision","missing","D2","V","head","time","reorder","same","hook"])
def test_samples(defect):
    from experiments.E013.audit import capture,validate
    meta,keys,links,raw=capture(DATA/"timing")
    d=next(r for r in raw[0]if '/D/'in r[0]and r[11])
    v=next(r for r in raw[0]if '/V/'in r[0])
    if defect=="unit":meta['unit']='us'
    if defect=="train":links[0][-1]=next(k for k,_ in keys if k.startswith('hold/'))
    if defect=="collision":keys.append(keys[0])
    if defect=="missing":raw[0].pop()
    if defect=="D2":d[11]=0
    if defect=="V":v[4]=0
    if defect=="head":v[-1]+=1
    if defect=="time":d[1]+=1
    if defect=="reorder":raw[0].reverse()
    if defect=="same":links[1][:3]=links[0][:3]
    if defect=="hook":meta['hooks']['V']=0
    if defect=='clean':validate(meta,keys,links,raw)
    else:
        with pytest.raises(ValueError):validate(meta,keys,links,raw)


@pytest.mark.parametrize("defect",["clean","row","path","padding","argmax","frozen","flip","member"])
def test_path(defect):
    from experiments.E013.audit import rows
    a=read(DATA/'model/work.jsonl.gz')
    if defect=='clean':rows(a)
    else:
        idx={'row':6,'path':5,'padding':6,'argmax':7,'frozen':13,'flip':8,'member':3}[defect]
        a[0][idx]={'path':[3],'padding':999,'member':'S02A'}.get(defect,-1)
        with pytest.raises(ValueError):rows(a)


@pytest.mark.parametrize("what",["hidden","arrival","future"])
def test_blind(what):
    from experiments.E013.counter import counter
    assert counter(what)


def test_reprice():
    from experiments.E013.audit import independent
    assert independent(DATA/'timing',DATA/'offline')['pooled']==4902


def test_no_ml():
    import subprocess,sys
    subprocess.run([sys.executable,"-S","-c","import experiments.E013.audit,sys;assert not set(sys.modules)&{'torch','transformers','simpy','experiments.E013.fit','experiments.E013.bench'}"],check=True)
