from collections import Counter,defaultdict
from hashlib import sha256
import csv,gzip,json,math,shutil
import pytest
from experiments.E012 import adapter,integer,verify,model_check
from experiments.E012.matrix import TRACE,configs
from experiments.E012.collect import save
from experiments.E012.measure import acquisition
from experiments.E012.codec import ROOT
from specsim.e011 import run,rebuild


def make(tmp,mode):
    folder=tmp/'results/E012/trace'
    folder.mkdir(parents=True)
    (tmp/'experiments/E012').mkdir(parents=True)
    shutil.copy(ROOT/'codes.json',tmp/'experiments/E012')
    t=adapter.read(TRACE,'targets')
    b=adapter.read(TRACE,'trees')
    root,child,_=b[0]['queries']
    if mode in ('reverse','one','query'):
        for r in b[:1 if mode=='one' else None]:
            r['queries'][0]['edges'].reverse()
            if mode=='query':r['queries'].reverse()
    if mode=='tiny': child['edges'][0].update(p=1e-10,u=0,q=0)
    if mode=='boundary': root['boundary']=100.
    if mode=='rank':root['edges'][1]['rank']=1
    if mode=='duplicate':root['edges'][1]['id']=253
    if mode=='raw':root['raw'].reverse()
    if mode=='odds': root['edges'][0]['logit']+=.2
    if mode=='tail': child['edges'][0].update(p=.9,u=900000,q=158)
    if mode=='margin':child['margin']=0
    if mode in ('tie','uniform','saturated','eosbranch'):
        a,b2=root['edges']
        if mode=='eosbranch':
            a['id']=0
            root['raw'][0]=0
            b[0]['queries'].pop(1)
        else:
            a['id'],b2['id']=247,253
            root.update(raw=[247,253],margin=0.,boundary=0. if mode=='uniform' else 1000. if mode=='saturated' else 1.)
            for e in (a,b2):
                p={'uniform':1/50277,'tie':.1,'saturated':.5}[mode]
                e.update(logit=1.,p=p,u=int(p*1e6),q=int(p*1000))
            for q in b[0]['queries'][1:]:
                e=q['edges'][0];e['q']=a['u']*e['u']//10**9
    if mode=='diff':
        t[0]['steps'][0]['margin']+=1e-6
        e=child['edges'][0]
        e.update(p=.0001,q=0,u=100)
    if mode in ('early','last','short'):
        n=12 if mode=='last' else 1
        for k in ('tokens','steps','causal','margins'):t[0][k]=t[0][k][:n]
        if mode!='short':
            t[0]['tokens'][-1]=t[0]['causal'][-1]=t[0]['steps'][-1]['raw']=0
            t[0]['stop']='eos'
        b=[r for r in b if r['id']!='S01A' or len(r['prefix'])<n]
    save(folder,'targets',t);save(folder,'trees',b)
    (folder/'environment.json').write_text(json.dumps(dict(digests={p.name:sha256(p.read_bytes()).hexdigest()for p in folder.glob('*.gz')})))
    return folder


def cover(tmp,path):
    acquisition(tmp,path,defaultdict(Counter))
    with (tmp/'coverage.csv').open()as f:rows=list(csv.DictReader(f))
    return [sum(int(r[k])for r in rows)for k in ('roots','top1','top2')]


@pytest.mark.parametrize("mode",["reverse","one","query"])
def test_order(tmp_path,mode):
    p=make(tmp_path,mode)
    assert integer.reference(p)==integer.reference(TRACE)
    assert list(adapter.requests(p))==list(adapter.requests(TRACE))
    assert cover(tmp_path,p)==[384,237,286]
    assert not model_check.difference(TRACE,p)['affected']


@pytest.mark.parametrize('mode',['tiny','boundary','rank','duplicate','raw','odds','tail','margin'])
@pytest.mark.parametrize('side',['publisher','reference'])
def test_bad(tmp_path,mode,side):
    path=make(tmp_path,mode)
    with pytest.raises(ValueError):
        if side=='publisher':list(adapter.requests(path))
        else:integer.reference(path)


@pytest.mark.parametrize('mode',['tie','uniform','saturated','eosbranch','last'])
def test_positive(tmp_path,mode):
    p=make(tmp_path,mode)
    integer.reference(p)
    assert len(list(adapter.requests(p)))==32


def eos_run(tmp):
    p=make(tmp,'early')
    c=next(configs(p,'prob'))[1]
    c['cases'][0].update(models=c['cases'][0]['models'][:1],policies=['deadline_tree'],rules=['deadline'],fixed=[])
    cfg=tmp/'input.json'
    cfg.write_text(json.dumps(c))
    out=tmp/'matrix/prob/S01/raw'
    run(cfg,out);rebuild(out/'events.jsonl',tmp/'replay')
    assert all(f.read_bytes()==(out/f.name).read_bytes()for f in (tmp/'replay').glob('*.csv'))
    return p,out


def test_eos(tmp_path):
    p,out=eos_run(tmp_path)
    ys=integer.reference(p)[0]
    assert ys['S01A']==[0]
    verify.check_delivery(out,ys,12)


@pytest.mark.parametrize('mode',['more','less','stop','token','time','short'])
def test_delivery(tmp_path,mode):
    p,out=eos_run(tmp_path)
    if mode=='short':
        with pytest.raises(ValueError):integer.reference(make(tmp_path/'short',mode))
        return
    path=out/('requests.csv' if mode=='stop' else 'tokens.csv')
    data=path.read_text().splitlines()
    if mode=='more':data.append(data[1])
    if mode=='less':del data[1]
    if mode=='stop':data[1]=data[1].replace('eos','limit')
    if mode=='token':data[1]=data[1].replace('␃',chr(0xf0011))
    if mode=='time':
        words=data[1].split(',');words[4]='999';data[1]=','.join(words)
    path.write_text('\n'.join(data)+'\n')
    with pytest.raises(ValueError):verify.check_delivery(out,integer.reference(p)[0],12)


def test_layered(tmp_path):
    p=make(tmp_path,'diff')
    layers=model_check.difference(TRACE,p)['layers']
    for k in ('margin','u','q','zero'):
        assert layers[k]['count']==1 and layers[k]['first']
    assert layers['target']['count']==0
    from experiments.E013.impact import compare
    changes=compare(TRACE,p,['S01'],policies=['root_only'])
    assert not any(changes[k]['count']for k in ('actions','deliveries','slo'))
