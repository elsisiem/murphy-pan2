import json,urllib.request,time,os
import os; R=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","raw")
c=json.load(open(R+"/cands2.json"))
for i,o in enumerate(c):
  o["id"]=f"c{i:03d}"; f=f"{R}/{o['id']}.jpg"
  if os.path.exists(f): continue
  for k in range(5):
    try:
      open(f,"wb").write(urllib.request.urlopen(urllib.request.Request(o["thumb"],headers={"User-Agent":"murphy-hack/1.0 (hackathon)"}),timeout=30).read());break
    except Exception as e: time.sleep(3+k*5)
  time.sleep(0.7)
json.dump(c,open(R+"/cands2.json","w"),indent=1);print("DONE",flush=True)
