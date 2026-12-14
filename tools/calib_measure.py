import json,sys
import os; _M=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,_M)
from agents import measure as M
R=os.path.join(_M,'runs')+'/'
lab=json.load(open(os.path.join(_M,'bench','qa','labels.json'))); out={}
cache={}
for k,(v,_) in lab.items():
    run,arm=k.split('/'); 
    import os
    p=R+run+'/'+arm+'.mp4'
    if not os.path.exists(p): continue
    r=cache.setdefault(run,json.load(open(R+run+'/run.json')))
    a=r['arms'][arm]; aid=a.get('attack_id') or a.get('hazard_id')
    at=next((x for x in r['attacks'] if x['id']==aid),None)
    if not at: print('skip',k); continue
    f=M.features(p,at['pin']); out[k]=dict(label=v,f=f,s=M.score(f))
    print(k,v,round(out[k]['s'],2),{a:round(b,3) for a,b in f.items()},flush=True)
json.dump(out,open('/tmp/calib.json','w'))
