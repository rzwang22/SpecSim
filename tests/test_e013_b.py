import pytest
from experiments.E013.work import read,DATA


@pytest.mark.parametrize("d,v,expected",[(2,5,[11,9,9,8,['S02','S03']]),(1,5,[14,12,12,8,['S02','S08']]),
 (3,5,[8,8,8,8,[]]),(4,5,[8,8,8,8,[]]),(2,4,[14,12,12,16,[]]),(2,6,[8,8,8,8,[]])])
def test_anchor(d,v,expected):
    from experiments.E013.online import evaluate,anchor
    assert anchor(evaluate(d,v))==expected


def test_frozen():
    assert len(read(DATA/'work.jsonl.gz'))==769


def test_map():
    from experiments.E013.bench import mapping
    keys,link=mapping()
    assert len(link)==769+577
    assert len(keys)==140+135+179+194
    assert len(set(link.values()))==len(keys)
    for key,work in keys.items():
        assert key.startswith("train" if work["flow"] in ("S01","S04","S05","S06")else "hold")


@pytest.mark.parametrize("stage",["V","D"])
def test_shape(stage):
    from experiments.E013.bench import shape
    m=[dict(x=[1]*7,paths=[[4],[4,3]],prefix=[2]*11,pool=[[[4],20]]),dict(x=[1]*11,paths=[],prefix=[],pool=[[[0],5],[[3],4]])]
    r=shape(stage,m)
    if stage=="V":assert (r['L'],r['head'],r['pad'],r['S'])==(4,22,2,11)
    else:assert r['branch_lengths']==[12] and r['head']==22


def test_no_branch():
    from experiments.E013.bench import shape
    r=shape('D',[dict(x=[3]*14,paths=[],prefix=[3]*11,pool=[[[9],500]])])
    assert r['branch_lengths']==[]


def test_timing():
    from experiments.E013.bench import quartiles
    assert quartiles([2,5,3,4])[:3]==[2.75,3.5,4.25]


def test_probes_do_not_need_drafts():
    from experiments.E013.bench import mechanisms,shape
    assert [shape('V',r['members'])['L']for _,r in mechanisms()]==[3,3,2,2,2,2]
