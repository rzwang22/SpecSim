"""One or both requested streams, including normal and normalized clocks."""
import json,sys
from pathlib import Path
from .online import execute,PLAN,DATA


def case(out,flows):
    if not flows:flows=['S02','S03']
    if not set(flows)<={'S02','S03'}:raise ValueError('choose S02 or S03')
    grids={f'{d}-{v}':(d,v,1,7,['tiered'])for d,v in PLAN['anchors']}
    grids['3-5-F8']=3,5,1,8,['tiered']
    grids['pooled']=json.loads((DATA/'offline/metrics.json').read_bytes())['prices']['pooled']['D_tick'],5000,1000,7,['equal','tiered']
    trials,_=execute(out,grids,flows)
    for t in trials:
        if t['policy']=='deadline_tree':print(t['grid'],t['goal'],t['flow'],t['ok'],t['late'])


if __name__=='__main__':case(Path(sys.argv[1]),sys.argv[2:])
