"""Isolate the eager attention FP32 softmax cast, only for precision diagnostics."""
from pathlib import Path
import json,sys
from unittest.mock import patch
from .model import complete,summary,serial
from .backend import load,forward,inputs
from .work import dump


def diagnose(out):
    torch,_,net=load()
    groups=list(complete())
    net.double()
    softmax=torch.nn.functional.softmax
    results=[]
    calls=0
    def promote(x,*args,**kwargs):
        nonlocal calls
        if x.dtype==torch.float64 and kwargs.get('dtype')==torch.float32:
            calls+=1
            kwargs['dtype']=x.dtype
        return softmax(x,*args,**kwargs)
    with torch.inference_mode(),patch.object(torch.nn.functional,'softmax',promote):
        for probe in json.loads((out/'model.json').read_bytes())['fp64']:
            r=probe['row']
            assert r[0]=='full'
            m=groups[r[2]-1]['members']
            i=next(j for j,item in enumerate(m) if item['id']==r[3])
            assert len(m[i]['prefix'])==r[4]
            y=serial(net,m[i]['x']+r[5])
            z=forward(net,inputs(m))[0][i,r[6],:50277]
            results.append(dict(key=r[:7],causal=summary(y),tree=summary(z),max_abs=float((y-z).abs().max())))
    assert calls>0
    dump(out/'precision.json',dict(promoted_softmax_calls=calls,checks=results))
    print(results)


if __name__=='__main__':diagnose(Path(sys.argv[1]))
