import pytest

X=[11,12,13]
P=[[31],[17],[17,23]]


def test_count():
    assert 384+1471==1855


def test_mask():
    from experiments.E013.backend import layout
    r=layout(X,P)
    assert r['ids']==X+[31,17,23]
    assert r['pos']==[0,1,2,3,3,4]
    assert r['see']==[[0],[0,1],[0,1,2],[0,1,2,3],[0,1,2,4],[0,1,2,4,5]]
    assert r['rows']==[2,3,4,5]


@pytest.mark.parametrize("paths",[[[9,4]],[[3],[3]],[[0],[0,2]],[[]],[[False]],[[50277]]])
def test_invalid(paths):
    from experiments.E013.backend import layout
    with pytest.raises(ValueError):layout(X,paths)


@pytest.mark.parametrize("mode",["tri","pos","root","pad","cross","clean","other","mutate"])
def test_isolation(mode):
    from experiments.E013.backend import layout
    from experiments.E013.structure import check
    paths=P if mode!='other' else [[17],[17,23],[31]]
    r=layout(X,paths,width=7)
    if mode=='tri':r['see'][-2]=list(range(6))
    if mode=='pad':r['see'][2].append(6)
    if mode=='root':r['rows'][0]=0
    if mode=='pos':r['pos'][4]=4
    if mode=='cross':r['ids'][0]=41
    if mode=='mutate':
        s=layout(X,[[42],[17],[17,23]],width=7)
        assert [r['ids'][i]for i in r['see'][5]]==[s['ids'][i]for i in s['see'][5]]
    if mode in ('mutate','clean','other'):check(X,paths,r)
    else:
        with pytest.raises(ValueError):check(X,paths,r)


@pytest.mark.parametrize('pred,remain,expected',[
    ([17,99,23,41],3,([17,23,41],2,'bonus')),
    ([17,99,24,41],3,([17,24],1,'correction')),
    ([0,99,23,41],3,([0],0,'correction')),
    ([17,99,23,41],2,([17,23],2,'accepted')),
    ([41,99,17,23],3,([41],0,'correction'))])
def test_parent(pred,remain,expected):
    from experiments.E013.backend import descend
    assert descend(P,pred,remain)==expected


def test_rows():
    from experiments.E013.work import extract
    work=list(extract())
    assert len({r['case'] for r in work})==40
    assert any(any(len(z)==2 for z in m['paths'])for r in work for m in r['members'])
    assert any(len(m['paths'])==2 and len(m['paths'][1])==1 for r in work for m in r['members'])
