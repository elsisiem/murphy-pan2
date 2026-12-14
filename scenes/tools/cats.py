import json,re,urllib.request,urllib.parse,html,time
import os; R=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","raw")
C={"construction":["Scaffolding","Construction sites","Scaffolds in construction"],
"warehouse":["Forklifts","Pallets","Warehouses","Loading docks"],
"robot":["Industrial robots","Articulated robots","Robotic arms","Collaborative robots"],
"lab":["Laboratory glassware","Chemical laboratories","Laboratory equipment"],
"gym":["Gyms","Barbells","Dumbbells","Weight rooms"],
"kitchen":["Kitchens","Kitchen utensils","Cooking pots","Restaurant kitchens"],
"office":["Classrooms","Offices","Computer monitors in offices","Bookshelves"]}
res=[];seen=set()
def get(u):
  for k in range(6):
    time.sleep(3+k*5)
    try: return json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"murphy-hack/1.0 (hackathon)"}),timeout=25))
    except Exception as e: print("retry",e,flush=True)
for dom,cs in C.items():
  for c in cs:
    d=get("https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"categorymembers","gcmtitle":"Category:"+c,"gcmtype":"file","gcmlimit":40,"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":1400,"format":"json"}))
    if not d: continue
    for p in d.get("query",{}).get("pages",{}).values():
      ii=p["imageinfo"][0]; m=ii["extmetadata"]; lic=m.get("LicenseShortName",{}).get("value","")
      if not re.search(r"CC0|CC BY|Public|PD",lic) or p["title"] in seen: continue
      if not p["title"].lower().endswith((".jpg",".jpeg")) or ii["width"]<1400 or ii["width"]<ii["height"]*1.35: continue
      seen.add(p["title"])
      res.append(dict(domain=dom,title=p["title"],thumb=ii["thumburl"],page=ii["descriptionurl"],licence=lic,author=re.sub("<[^>]+>","",m.get("Artist",{}).get("value","")).strip()[:80],desc=html.unescape(re.sub("<[^>]+>","",m.get("ImageDescription",{}).get("value","")))[:120]))
    print(c,len(res),flush=True)
    json.dump(res,open(R+"/cands2.json","w"),indent=1)
print("DONE")
