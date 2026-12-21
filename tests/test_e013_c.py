from fractions import Fraction
import pytest


@pytest.mark.parametrize("d,v,tick",[(2,5,2000),(1,16,313),(1,100000,1),(15001,10000,7501)])
def test_price(d,v,tick):
    from experiments.E013.fit import price
    assert price(d,v)==tick


@pytest.mark.parametrize("x,y",[(0,3),(5,0),(-1,4)])
def test_bad(x,y):
    from experiments.E013.fit import price
    with pytest.raises(ValueError):price(x,y)


def test_errors():
    from experiments.E013.fit import errors
    r=errors([('x',10,20,False,1),('y',30,25,True,1)])
    assert (r['mae'],r['wape'],r['fallback'],r['worst'])==(7.5,.375,.5,'x')
    assert r['medape']==pytest.approx(7/12)


@pytest.mark.parametrize("n,b",[(8,0),(9,1),(16,1),(17,2),(24,2),(25,3)])
def test_bin(n,b):
    from experiments.E013.fit import bucket
    assert bucket(n)==b


def test_median():
    from experiments.E013.fit import middle
    assert middle([2,3])==Fraction(5,2)


def test_replacement():
    from experiments.E013.fit import load,fit,prices
    from experiments.E013.online import evaluate
    import copy
    frame=load()
    other=copy.deepcopy(frame)
    for k,r in other.items():
        if k.startswith("hold/"):
            for part in r['values'].values():
                for field in part:part[field]*=101
    for weight in (True,False):
        assert fit(frame,weight)==fit(other,weight)
    a,b=prices(frame),prices(other)
    assert a==b
    for k in a:
        assert evaluate(a[k]['D_tick'],5000,1000,flows=['S02'])==evaluate(b[k]['D_tick'],5000,1000,flows=['S02'])


def test_missing():
    from experiments.E013.fit import load,prices
    with pytest.raises(ValueError):prices({k:r for k,r in load().items()if k.startswith('hold/')})


def test_clock():
    from experiments.E013.online import anchor,evaluate
    assert anchor(evaluate(2000,5000,scale=1000))==[11,9,9,8,['S02','S03']]
