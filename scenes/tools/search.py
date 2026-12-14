import sys,json,re,urllib.request,urllib.parse,os,html
import os; R=os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","raw")
Q={
"construction":["scaffolding workers building site","construction site scaffold planks ladder","construction materials stacked on scaffold","bricklayer scaffold building"],
"warehouse":["warehouse pallets forklift","loading dock pallets boxes","warehouse stacked boxes racking","forklift pallet stack"],
"robot":["industrial robot arm workcell table","robot arm laboratory table objects","collaborative robot arm workstation","robotic arm pick and place"],
"lab":["laboratory bench glassware bottles","chemistry lab flasks bench","laboratory beakers shelf","lab reagent bottles bench"],
"gym":["gym barbell rack plates","weight room dumbbells rack","gym weight plates barbell","fitness center dumbbell rack"],
"kitchen":["kitchen counter pots knives","kitchen stove pots pans","restaurant kitchen counter utensils","home kitchen cutting board knife"],
"office":["classroom desks shelves","office desk monitor cup","office shelves monitors","school classroom bookshelf"],
}
out=[]
for dom,qs in Q.items():
  for q in qs:
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":"filetype:bitmap "+q,"gsrnamespace":6,"gsrlimit":8,"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":1400,"format":"json"})
    import time
    d=None
    for k in range(5):
      time.sleep(4+k*6)
      try: d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"murphy-hack/1.0 (hackathon; contact via repo)"}),timeout=20));break
      except Exception as e: print("retry",q,e)
    if not d: continue
    for p in d.get("query",{}).get("pages",{}).values():
      ii=p["imageinfo"][0]; m=ii["extmetadata"]
      lic=m.get("LicenseShortName",{}).get("value","")
      if not re.search(r"CC0|CC BY|Public|PD",lic): continue
      if ii["width"]<1500 or ii["width"]<ii["height"]*1.3: continue
      out.append(dict(domain=dom,title=p["title"],thumb=ii["thumburl"],page=ii["descriptionurl"],licence=lic,author=re.sub("<[^>]+>","",m.get("Artist",{}).get("value","")).strip()[:80],desc=html.unescape(re.sub("<[^>]+>","",m.get("ImageDescription",{}).get("value","")))[:120]))
seen=set();res=[]
for o in out:
  if o["title"] in seen: continue
  seen.add(o["title"]);res.append(o)
json.dump(res,open(R+"/cands.json","w"),indent=1)
print(len(res))
