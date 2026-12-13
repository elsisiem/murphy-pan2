/* MURPHY stage (v3) — web/stage/stage.js (L3). Plain JS, no build. Contract: server/CONTRACT.md.
   Modes:  /stage/            live: polls /api/stage/current, catches up from run.json, then follows SSE
           /stage/?run=<id>   replay a recorded run on its own clock, long waits capped (REPLAY badge)
           /stage/?sse=<id>   server-side replay over SSE (same code path as live)
           /stage/?fixture=1  replay web/stage/fixture/run.json (FIXTURE badge, no server needed); &auto=1 starts at once
   Extras: &speed=4 · &at=<hazards|seeds|cf|dose|robust|jha> (jump to that screen, fully populated, and hold) · &zoom=0
   Keys:   R replay fallback · F fullscreen · Z zoom · 1-9 hero scenes · → next screen · U judge's control · Esc idle
   Every estimate is recomputed here from per-clip verdicts (Wilson 95%, Newcombe for the effect), so the
   screen is right even if an `estimate` / `effect` event is missed; server tier / dose / robustness text is used as sent. */
(function(){
'use strict';
const UI=window.MurphyUI, EV=window.MurphyEvents, h=UI.h, f2=UI.f2;
const $=s=>document.querySelector(s);
const qs=new URLSearchParams(location.search);
const SPEED=Math.max(.25,parseFloat(qs.get('speed'))||1);
const AT=qs.get('at');
const FIXTURE=qs.get('fixture')==='1';
const SCREENS=['hazards','seeds','cf','dose','robust','jha'];
const IDX=s=>SCREENS.indexOf(s);
const LEVELS=['light','moderate','severe'];
const P={pinsMin:5200,dwell:4800,afterTier:6500,maxGap:6000};
const MIN_GAP={attacks:2600,wave:500,clip_ready:380,verdict:480,estimate:0,hazards:300,headline:700,fix:1600,effect:300,tier:600,dose:250,robustness:250,report_ready:1800,done:200};
const HIER={position:'Elimination',elimination:'Elimination',substitution:'Substitution',attachment:'Engineering',barrier:'Engineering',engineering:'Engineering',administrative:'Administrative'};
const VTXT={broke:'failed',held:'held',unclear:'unclear'};

/* ---------------------------------------------------------------- fit 1920x1080 */
function fit(){const s=Math.min(innerWidth/1920,innerHeight/1080);
  $('#fit').style.transform='translate('+((innerWidth-1920*s)/2)+'px,'+((innerHeight-1080*s)/2)+'px) scale('+s+')'}
addEventListener('resize',fit);fit();UI.injectInk();

/* ---------------------------------------------------------------- state */
let S=null,gen=0,sub=null,instant=false,held=false,mode='idle';
let zoomAll=qs.get('zoom')!=='0';
let lastRunId=null,fallbackId=null;
const line=UI.typer($('#line'),{cps:150});
function fresh(id){return {id,photo:null,scene:null,domain:null,K:null,attacks:[],arms:{},headline:null,trial:null,userTrial:null,tier:null,tierReason:null,userTier:null,
  srv:{effect:null,userEffect:null,dose:null,robust:null},report:null,jha:null,cells:{},built:{},ui:{},mark:{clip:{},upd:{}},timers:[],t0:performance.now(),done:false,failed:false,catchN:0}}
const now=()=>performance.now();
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const until=(t0,min)=>t0?Math.max(0,t0+min/SPEED-now()):0;
const cur=()=>document.body.dataset.screen;

/* ---------------------------------------------------------------- arms → sets → estimates */
function norm(a){if(a&&a.hazard_id)a.attack_id=a.hazard_id;return a}
function kindOf(a){const r=String(a.role||'').toLowerCase();
  if(/^(dose|sweep)/.test(r))return 'dose';
  if(/^(adv|escalate|flank|reattack)/.test(r))return 'adv';
  if(r==='hazard'||r==='baseline')return 'baseline';
  if(r==='placebo')return 'placebo';
  if(r==='userfix')return 'userfix';
  if(/^(fix|reseed|seed3)/.test(r))return 'fix';
  return r||'baseline'}
function doseBase(a){return /fix/.test(String(a.side||a.base||'')+' '+String(a.role)+' '+String(a.arm))?'fix':'baseline'}
const live=a=>a&&!a.superseded;
function arms(pred){return Object.values(S.arms).filter(a=>live(a)&&pred(a)).sort((a,b)=>(a.k||0)-(b.k||0)||(a.seed||0)-(b.seed||0))}
function headId(){return S.headline||(S.trial&&S.trial.attack_id)||(S.attacks[0]&&S.attacks[0].id)||null}
function setArms(set,hid){let list=arms(a=>kindOf(a)===set&&a.attack_id===hid);
  if(set==='fix'&&S.trial&&S.trial.role&&list.some(a=>a.role===S.trial.role))list=list.filter(a=>a.role===S.trial.role);return list}
function est(list){const k=list.filter(a=>a.verdict==='broke').length,n=list.filter(a=>a.verdict==='broke'||a.verdict==='held').length;
  const e=UI.wilson(k,n);e.unclear=list.filter(a=>a.verdict==='unclear').length;e.total=list.length;e.pending=list.filter(a=>!a.verdict&&a.status!=='error').length;return e}
function attackOf(arm){if(!arm)return null;return S.attacks.find(a=>a.id===arm.attack_id)||S.attacks.find(a=>a.id===headId())||null}
function pinOf(arm){const a=attackOf(arm);return a&&a.pin&&a.pin.x!=null?a.pin:null}
function hazTitle(a){const t=String(a.hazard||a.title||a.target||a.watch||a.law||'');return t.charAt(0).toUpperCase()+t.slice(1)}
function tierCalc(b,p,f){ if(!b||!p||!f||b.pending||p.pending||f.pending||!p.n||!f.n)return null;const d=UI.diffCI(p,f);
  if(f.hi<p.lo||(d.d>=2/3-1e-9&&b.n&&b.k===b.n))return 'verified';if(p.p>0&&f.p>=p.p)return 'refuted';return 'inconclusive'}
const TIER=t=>({broken:'refuted',no_failure:'inconclusive'}[t]||t);
const short=s=>String(s||'').replace(/\.$/,'');
const nClips=()=>Object.values(S.arms).filter(a=>live(a)&&a.video).length;

/* ---------------------------------------------------------------- chrome */
function show(name){
  if(cur()===name)return;document.body.dataset.screen=name;const j=IDX(name);
  document.querySelectorAll('#rail li').forEach(li=>{const i=IDX(li.dataset.p);li.classList.toggle('on',i===j);li.classList.toggle('done',j>=0&&i<j)});
  document.querySelectorAll('.screen video').forEach(v=>{if(v.closest('.screen').id==='s-'+name){if(v.dataset.ready)v.play().catch(()=>{})}else v.pause()});
  resync();
}
function resync(){document.querySelectorAll('#s-'+cur()+' video').forEach(v=>{if(v.dataset.ready){try{v.currentTime=0}catch(e){}v.play().catch(()=>{})}})}
function setMode(m){mode=m;const b=$('#mode');b.hidden=m==='idle';
  if(m==='live'){b.textContent='LIVE';b.className='badge badge--live'}else if(m==='replay'){b.textContent='REPLAY';b.className='badge'}
  else if(m==='fixture'){b.textContent='FIXTURE REPLAY';b.className='badge badge--grey'}}
function log(t){if(instant||S&&S.catchN>0)line.set(t);else line.say(t)}
function err(msg){let e=$('#err');if(!msg){if(e)e.remove();return}
  if(!e){e=h('div');e.id='err';$('#stage').append(e)}e.textContent=msg;clearTimeout(err.t);err.t=setTimeout(()=>e.remove(),9000)}
setInterval(()=>{const c=$('#clock');if(!S||mode==='idle'){c.textContent='';return}if(S.done||held)return;const s=Math.floor((now()-S.t0)/1000);const n=nClips();
  c.textContent='T+'+String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')+(n?' · '+n+' clips':'')},500);

/* ---------------------------------------------------------------- clip cells */
function evFrame(a){const u=a&&(a.video||a.url);if(!u)return null;const ef=((a.critic&&a.critic.evidence_frames)||a.evidence_frames||[]).filter(Number.isInteger);const n=Math.min(8,Math.max(1,ef.length?ef[ef.length-1]:8));return String(u).replace(/\.mp4.*$/,'_f'+n+'.jpg')}
function makeVid(arm){
  const v=h('div','vid');const pin=pinOf(arm);
  const poster=h('img','poster');poster.src=evFrame(arm)||S.photo||'';poster.alt='';poster.onerror=()=>{poster.onerror=null;poster.src=S.photo||''};
  const video=h('video');video.muted=true;video.playsInline=true;video.loop=false;video.preload='auto';
  const o=pin?(pin.x*100)+'% '+(pin.y*100)+'%':'50% 50%';video.style.transformOrigin=o;poster.style.transformOrigin=o;
  if(pin){v.classList.add('zoomable');if(zoomAll)v.classList.add('zoom')}
  const sim=h('div','sim');sim.append(h('i','sim-dot'),h('span',null,'rendering'));
  v.append(poster,video,sim,h('span','zm','2×'));if(pin)v.onclick=()=>v.classList.toggle('zoom');
  return {el:v,video,sim};
}
function loadVid(V,url){
  if(!url||V.video.dataset.src===url)return;V.video.dataset.src=url;V.video.src=url;
  V.video.addEventListener('loadeddata',()=>{V.el.classList.add('ready');V.video.dataset.ready='1';try{if(V.video.duration)V.video.currentTime=Math.max(0,V.video.duration-0.15)}catch(e){}
    const sc=V.el.closest('.screen');if(sc&&sc.id==='s-'+cur()){V.video.play().catch(()=>{});clearTimeout(resync.t);resync.t=setTimeout(resync,150)}},{once:true});
}
function cellFor(arm,cont,opts={}){
  const list=S.cells[arm.arm]||(S.cells[arm.arm]=[]);let c=list.find(x=>x.cont===cont);if(c)return c;
  const el=h('div','cell');const V=makeVid(arm);const f=h('div','cell-f');
  const chip=h('span');f.append(h('span',null,(opts.label?opts.label+' · ':'')+'seed '+(arm.seed!=null?arm.seed:'–')),chip);el.append(V.el,f);
  const s=opts.sentence?h('p','cell-s'):null;if(s)el.append(s);
  cont.append(el);c={cont,el,V,chip,s,f};list.push(c);updateCell(c,arm);fitCells(cont);return c;
}
function updateCell(c,arm){
  if(arm.video)loadVid(c.V,arm.video);
  const v=arm.verdict,bad=arm.status==='error';c.el.classList.remove('broke','held','unclear');if(v)c.el.classList.add(v);
  const chip=UI.vchip(v||(bad?'unclear':'pending'));if(bad){chip.textContent='Render error';c.V.sim.lastChild.textContent='no clip'}
  else if(!v&&arm.video)chip.textContent='Critic reading';c.chip.replaceWith(chip);c.chip=chip;
  const pl=arm.pan2_label&&typeof arm.pan2_label==='object'?(arm.pan2_label.label||arm.pan2_label.verdict):arm.pan2_label;
  if(v&&pl&&['broke','held'].includes(pl)&&['broke','held'].includes(v)&&pl!==v&&!c.f.querySelector('.lint'))c.chip.before(h('span','lint lint--bad','caption ≠ video'));
  if(c.s)c.s.textContent=(arm.critic&&arm.critic.what_happened)||(bad?'Render failed; excluded from the estimate.':'');
}
function fitCells(cont){const n=Math.max(cont.children.length,+cont.dataset.k||0,1),max=+cont.dataset.max||330,avail=+cont.dataset.avail||1080;
  cont.style.setProperty('--tw',Math.floor(Math.min(max,(avail-(n-1)*10)/n))+'px')}
function cells(max,avail,k){const c=h('div','cells');c.dataset.max=max;c.dataset.avail=avail;if(k)c.dataset.k=k;fitCells(c);return c}
function estPanel(tone,label){const el=h('div','est');const p=h('div','est-p','–');const bar=UI.ciBar(null,{tone});const ci=h('div','est-ci','');const n=h('div','est-n','');
  el.append(h('div','est-k',label||'P(failure)'),p,bar,ci,n);
  return {el,set(e){ if(!e||e.p==null){p.textContent='–';ci.textContent='';n.textContent=e&&e.total?(e.pending?'awaiting '+e.pending+' verdict'+(e.pending===1?'':'s'):'no decided clips'):'';bar.set(null);return}
    p.textContent=f2(e.p);p.append(h('small',null,e.k+' of '+e.n+' failed'));if(tone==='auto'){bar.classList.toggle('ci--fail',e.p>=.5);bar.classList.toggle('ci--ok',e.p<.5)}ci.textContent='95% CI  '+f2(e.lo)+' – '+f2(e.hi);
    n.textContent=(e.pending?e.pending+' pending · ':'')+'n = '+e.n+(e.n===1?' seed':' seeds')+(e.unclear?' · '+e.unclear+' unclear, excluded':'');bar.set(e)}}}
function lintMark(l){if(!l||l.ok==null)return null;return h('span','lint'+(l.ok?'':' lint--bad'),l.ok?'cause-only':'outcome word')}
function told(prompt,lint,label){const d=h('div','told');const k=h('div','told-k');k.append(h('span',null,label||'Told PAN 2'));const lm=lintMark(lint);if(lm)k.append(lm);d.append(k,h('p',null,prompt||''));return d}

/* ---------------------------------------------------------------- 01 hazards */
function buildHazards(){
  $('#haz-img').src=S.photo||'';const fig=$('#haz-fig'),list=$('#haz-list');fig.querySelectorAll('.pin').forEach(p=>p.remove());list.textContent='';
  $('#exhibit').textContent=(S.domain?S.domain+' · ':'')+'run '+S.id;
  $('#scene-text').textContent=S.scene||'Photo received. Identifying hazards.';$('#haz-k').textContent=S.attacks.length?S.attacks.length+' identified':'';
  S.ui.haz={};const g=gen;
  S.attacks.forEach((a,i)=>{
    const card=h('div','haz');const b=h('div','haz-b');const e=h('p','haz-e');e.append(h('b',null,'Initiating event'),a.trigger||'');
    const s=h('div','haz-s');s.append(h('i','sim-dot'),h('span',null,'queued for simulation'));
    b.append(h('p','haz-t',hazTitle(a)),e,h('p','haz-c',a.cause_prompt||''),s);card.append(h('span','pin-chip',i+1),b);list.append(card);S.ui.haz[a.id]={s,card};
    const d=instant||S.catchN>0?0:600*i+300;setTimeout(()=>{if(g!==gen)return;if(a.pin)fig.append(UI.pin(i+1,a.pin,{drop:!instant}));card.classList.add('in')},d/SPEED);
  });
  S.built.hazards=true;refresh();
}

/* ---------------------------------------------------------------- 02 seeds */
function buildSeeds(){
  const box=$('#seed-rows');box.textContent='';S.ui.seeds={};
  S.attacks.forEach((a,i)=>{
    const row=h('div','hrow');const info=h('div','rinfo');const hd=h('div','rinfo-h');hd.append(h('span','pin-chip',i+1),h('p','rinfo-t',hazTitle(a)));
    info.append(hd,told(a.cause_prompt,a.lint),h('span','tag','HEADLINE HAZARD'));
    const c=cells(330,1010,S.K||3);const ep=estPanel('fail','P(failure)');
    row.append(info,c,ep.el);box.append(row);S.ui.seeds[a.id]={row,c,ep};
  });
  S.built.seeds=true;Object.values(S.arms).forEach(place);refresh();
}

/* ---------------------------------------------------------------- 03 counterfactual */
function cfRow(set,L,k,title,clause,tone,max){
  const row=h('div','crow');row.dataset.set=set;const info=h('div');const rk=h('div','rk');rk.append(h('b',null,L),k);
  info.append(rk,h('h3','rt'+(title.length>20?' long':''),title),h('p','rc','“'+(clause||'')+'”'));
  const c=cells(max||287,1110,S.K||3);const ep=estPanel(tone,'P(failure | '+k.toLowerCase()+')');row.append(info,c,ep.el);$('#cf-rows').append(row);return S.ui.cf[set]={row,c,ep}}
function buildCF(){
  const t=S.trial||{},box=$('#cf-rows');box.textContent='';box.className='';S.ui.cf={};
  const a=S.attacks.find(x=>x.id===headId())||S.attacks[0]||{};const i=S.attacks.indexOf(a)+1;
  $('#cf-hint').textContent='hazard '+i+' · '+hazTitle(a);
  const from=(t.diff&&t.diff.from)||a.fragile_fact,to=(t.diff&&t.diff.to)||(t.fix&&t.fix.changed_fact),pto=(t.placebo_diff&&t.placebo_diff.to)||(t.placebo&&t.placebo.changed_fact);
  cfRow('baseline','A','Baseline','Nothing changed',from,'fail');
  cfRow('placebo','B','Placebo',short(t.placebo&&t.placebo.label)||'Irrelevant change',pto,'placebo');
  cfRow('fix','C','Fix',short(t.fix&&t.fix.label)||'Proposed control',to,'ok');
  const d=$('#cf-diff');d.textContent='';const cause=(t.prompts&&(t.prompts.hazard||t.prompts.baseline))||a.cause_prompt||'';const bk=h('div','band-k');bk.append(h('span',null,'The one clause that changes'));const lm=lintMark(a.lint);if(lm)bk.append(lm);
  const df=UI.diff(cause,from,to,'fix');if(cause.length+String(to||'').length>230)df.classList.add('long');d.append(bk,df,h('p','same','Actor, trigger, camera and seeds are byte-identical across the three arms.'));
  const e=$('#cf-effect');e.textContent='';const eff=h('div','eff');const big=h('b',null,'–');const sp=h('span',null,'awaiting verdicts');eff.append(big,sp);
  const bar=UI.ciBar(null,{signed:true,tone:'amber'});const ek=h('div','band-k');ek.append(h('span',null,'Effect = P(failure | placebo) − P(failure | fix)'));e.append(ek,eff,bar);
  S.ui.eff={big,sp,bar};$('#cf-tier').textContent='';$('#cf-tier').append(h('p','pend','Verdict pending: all three arms must finish on every seed.'));S.ui.tierShown=null;
  S.built.cf=true;if(S.userTrial)addUserRow();Object.values(S.arms).forEach(place);refresh();
}
function addUserRow(){ if(!S.built.cf||S.ui.cf.userfix)return;const t=S.userTrial;$('#cf-rows').className='four';
  ['baseline','placebo','fix'].forEach(k=>{S.ui.cf[k].c.dataset.max=210;fitCells(S.ui.cf[k].c)});
  cfRow('userfix','D','Judge\'s control',short(t.fix&&t.fix.label)||short(t.text)||'Submitted control',(t.diff&&t.diff.to)||(t.fix&&t.fix.changed_fact),'ok',210);
  Object.values(S.arms).forEach(place)}

/* ---------------------------------------------------------------- 04 dose–response */
function buildDose(){
  const g=$('#dose-grid');g.textContent='';S.ui.dose={slots:{},lv:{}};
  g.append(h('span'));LEVELS.forEach(l=>{const e=h('div','lv',l);const sm=h('small',null,'');e.append(sm);g.append(e);S.ui.dose.lv[l]=sm});
  [['baseline','Baseline'],['fix','With control']].forEach(([b,label])=>{g.append(h('div','rl',label));LEVELS.forEach(l=>{const s=h('div','slot cells');s.dataset.max=400;s.dataset.avail=314;fitCells(s);g.append(s);S.ui.dose.slots[b+':'+l]=s})});
  S.built.dose=true;Object.values(S.arms).forEach(place);
  const hid=headId();[['baseline',setArms('baseline',hid)],['fix',setArms('fix',hid)]].forEach(([b,list])=>{const s=S.ui.dose.slots[b+':moderate'];if(!s.children.length&&list[0])cellFor(list.find(a=>a.verdict==='broke')||list[0],s,{label:'1 of '+list.length})});
  refresh();
}
function doseData(){const hid=headId();const out={};
  LEVELS.forEach(l=>{out[l]={};['baseline','fix'].forEach(b=>{let list=arms(a=>kindOf(a)==='dose'&&String(a.level).toLowerCase()===l&&doseBase(a)===b);
    if(!list.length&&l==='moderate')list=setArms(b,hid);out[l][b]=est(list);if(list[0]&&b==='baseline')out[l].prompt=list[0].prompt})});
  const sv=S.srv.dose;if(sv&&Array.isArray(sv.levels))sv.levels.forEach(x=>{const l=String(x.level||'').toLowerCase();if(out[l]&&x.prompt)out[l].prompt=x.prompt});
  return out}
function drawDose(){
  const D=doseData(),W=760,H=650,L=70,R=30,T=52,B=70,pw=W-L-R,ph=H-T-B;const X=i=>L+pw*(i+.5)/3,Y=p=>T+ph*(1-p);
  const NS='http://www.w3.org/2000/svg';const el=(t,a,txt)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;return e};
  const svg=el('svg',{width:W,height:H,viewBox:'0 0 '+W+' '+H});
  [0,.25,.5,.75,1].forEach(p=>{svg.append(el('line',{x1:L,x2:W-R,y1:Y(p),y2:Y(p),stroke:p===0?'#8A8A8F':'#34343C','stroke-width':1}),el('text',{x:L-14,y:Y(p)+5,'text-anchor':'end',class:'ch-ax'},p.toFixed(2)))});
  svg.append(el('text',{x:18,y:T+ph/2,transform:'rotate(-90 18 '+(T+ph/2)+')','text-anchor':'middle',class:'ch-ax'},'P(failure), 95% CI'));
  svg.append(el('circle',{cx:L+8,cy:16,r:8,fill:'#FF3B30'}),el('text',{x:L+24,y:21,fill:'#F2EEE6',class:'ch-lab'},'BASELINE'),el('circle',{cx:L+158,cy:16,r:8,fill:'#2BD576'}),el('text',{x:L+174,y:21,fill:'#F2EEE6',class:'ch-lab'},'WITH CONTROL'));
  LEVELS.forEach((l,i)=>{svg.append(el('text',{x:X(i),y:H-30,'text-anchor':'middle',class:'ch-lv'},l.toUpperCase()));
    const b=D[l].baseline,f=D[l].fix;svg.append(el('text',{x:X(i),y:H-8,'text-anchor':'middle',class:'ch-ax'},b.total+f.total?'n = '+b.n+' baseline / '+f.n+' control':'not run'))});
  [['baseline','#FF3B30',-11],['fix','#2BD576',11]].forEach(([b,col,dx])=>{
    const all=LEVELS.map((l,i)=>({e:D[l][b],x:X(i)+dx}));const pts=all.filter(p=>p.e.p!=null);
    if(pts.length>1)svg.append(el('polyline',{points:pts.map(p=>p.x+','+Y(p.e.p)).join(' '),fill:'none',stroke:col,'stroke-width':3}));
    pts.forEach(p=>{svg.append(el('line',{x1:p.x,x2:p.x,y1:Y(p.e.hi),y2:Y(p.e.lo),stroke:col,'stroke-width':2,opacity:.5}),
      el('line',{x1:p.x-7,x2:p.x+7,y1:Y(p.e.hi),y2:Y(p.e.hi),stroke:col,'stroke-width':2,opacity:.5}),el('line',{x1:p.x-7,x2:p.x+7,y1:Y(p.e.lo),y2:Y(p.e.lo),stroke:col,'stroke-width':2,opacity:.5}),
      el('circle',{cx:p.x,cy:Y(p.e.p),r:10,fill:col,stroke:'#0D0D0F','stroke-width':3}))});
    all.filter(p=>p.e.p==null&&p.e.total&&!p.e.pending).forEach(p=>{svg.append(el('circle',{cx:p.x,cy:Y(.5),r:9,fill:'#0D0D0F',stroke:col,'stroke-width':2,'stroke-dasharray':'3 3'}),el('text',{x:p.x+(dx<0?-16:16),y:Y(.5)+5,'text-anchor':dx<0?'end':'start',class:'ch-ax'},'unclear'))});
  });
  const box=$('#dose-svg');box.textContent='';box.append(svg);
  const hd=S.attacks.find(a=>a.id===headId())||{};LEVELS.forEach(l=>{if(S.ui.dose.lv[l])S.ui.dose.lv[l].textContent=D[l].prompt||(l==='moderate'?hd.cause_prompt||'':'')});
  const thr=$('#dose-thr');thr.textContent='';const sv=S.srv.dose||{};
  if(sv.baseline_threshold||sv.fix_threshold){thr.append(h('b',null,'Baseline  '),String(sv.baseline_threshold||'–')+'.',h('br'),h('b',null,'With control  '),String(sv.fix_threshold||'–')+'.')}
  else{const txt=(typeof sv.text==='string'&&sv.text)||doseSentence(D);if(txt)thr.append(h('b',null,'Threshold  '),txt);else thr.append(h('span','dim','Threshold: awaiting the sweep.'))}
}
function doseSentence(D){const f=LEVELS.map(l=>D[l].fix);if(f.some(e=>e.pending)||f.every(e=>e.p==null))return '';
  const ok=LEVELS.filter((l,i)=>f[i].p!=null);const ff=ok.find(l=>D[l].fix.p>=.5);if(!ff)return 'The control held at every intensity tested.';
  const below=ok.slice(0,ok.indexOf(ff));return below.length?'The control holds up to '+below[below.length-1]+' contact and fails at '+ff+'.':'The control fails from '+ff+' contact.'}

/* ---------------------------------------------------------------- 05 robustness */
function buildRobust(){$('#rob-rows').textContent='';S.ui.rob={};S.built.robust=true;Object.values(S.arms).forEach(place);refresh()}
function robRow(key,arm){let r=S.ui.rob[key];if(r)return r;
  const row=h('div','arow');const info=h('div','rinfo');const kind=String(arm.kind||arm.role||'');const ak=h('div','ak');ak.append(h('span',null,/flank/.test(kind)?'New angle':/escal/.test(kind)?'Harder hit':'Adversarial cause'));const tag=h('span');ak.append(tag);
  info.append(ak,h('p','ad',/flank/.test(kind)?'A different cause that the control does not obviously cover.':'The same cause with a heavier, faster trigger.'),told(arm.prompt,arm.lint,'Told PAN 2'));
  const c=cells(420,850,2);const ep=estPanel('auto','P(failure | fix, this cause)');row.append(info,c,ep.el);$('#rob-rows').append(row);
  return S.ui.rob[key]={row,c,ep,tag}}
function robData(){const groups={};arms(a=>kindOf(a)==='adv').forEach(a=>{(groups[a.role]=groups[a.role]||[]).push(a)});
  const rows=Object.entries(groups).map(([key,list])=>{const e=est(list);return {key,e,defeated:e.pending?null:(e.n>0&&e.k===0)}});
  return {rows,k:rows.filter(r=>r.defeated===true).length,n:rows.length,pending:rows.some(r=>r.defeated===null)}}

/* ---------------------------------------------------------------- place + refresh */
function place(arm){ if(!live(arm))return;const k=kindOf(arm),hid=headId();
  if(k==='baseline'){const u=S.built.seeds&&S.ui.seeds[arm.attack_id];if(u)cellFor(arm,u.c,{sentence:true});
    if(S.built.cf&&arm.attack_id===hid)cellFor(arm,S.ui.cf.baseline.c)}
  else if(k==='placebo'||k==='fix'||k==='userfix'){if(S.built.cf&&arm.attack_id===hid&&S.ui.cf[k]&&(k!=='fix'||!S.trial||!S.trial.role||arm.role===S.trial.role||!/^fix/.test(arm.role)))cellFor(arm,S.ui.cf[k].c)}
  else if(k==='dose'){if(S.built.dose){const s=S.ui.dose.slots[doseBase(arm)+':'+String(arm.level).toLowerCase()];if(s)cellFor(arm,s)}}
  else if(k==='adv'){if(S.built.robust)cellFor(arm,robRow(arm.role,arm).c,{sentence:true})}
}
function refresh(){ if(!S)return;const hid=headId();
  S.attacks.forEach(a=>{const e=est(setArms('baseline',a.id));a._est=e;
    const u=S.ui.seeds&&S.ui.seeds[a.id];if(u){u.ep.set(e);u.row.classList.toggle('headline',!!S.headline&&a.id===hid)}
    const hz=S.built.hazards&&S.ui.haz&&S.ui.haz[a.id];if(hz&&e.total){hz.s.textContent='';if(e.p==null)hz.s.append(h('i','sim-dot'),h('span',null,'simulating '+e.total+' seeds'));
      else hz.s.append(h('span',null,'P(failure)'),h('b',null,f2(e.p)),UI.ciBar(e,{tone:'fail',axis:false}),h('span',null,e.k+'/'+e.n))}});
  if(S.built.cf){const b=est(setArms('baseline',hid)),p=est(setArms('placebo',hid)),f=est(setArms('fix',hid));
    S.ui.cf.baseline.ep.set(b);S.ui.cf.placebo.ep.set(p);S.ui.cf.fix.ep.set(f);S.cf={b,p,f};
    if(S.ui.cf.userfix){const u=est(setArms('userfix',hid));S.ui.cf.userfix.ep.set(u);S.cf.u=u}
    const ready=p.n&&f.n&&!p.pending&&!f.pending;let d=ready?UI.diffCI(p,f):null;const sv=S.srv.effect;if(d&&sv&&sv.effect!=null&&sv.n_fix===f.n&&sv.n_placebo===p.n)d={d:sv.effect,lo:sv.lo!=null?sv.lo:d.lo,hi:sv.hi!=null?sv.hi:d.hi};
    S.cf.d=d;const E=S.ui.eff;
    if(d){E.big.textContent=(d.d>0?'+':'')+f2(d.d);E.sp.textContent='95% CI  '+f2(d.lo)+' – '+f2(d.hi)+'\n'+f2(p.p)+' placebo − '+f2(f.p)+' fix';E.bar.set(d)}
    else{E.big.textContent='–';E.sp.textContent=(p.total+f.total)?'awaiting '+(p.pending+f.pending)+' verdicts':'awaiting clips';E.bar.set(null)}
    const tier=TIER(S.tier)||null;if(tier&&S.ui.tierShown!==tier){S.ui.tierShown=tier;const ts=$('#cf-tier');ts.textContent='';ts.append(UI.stamp(tier,{land:!instant&&!(S.catchN>0)}));if(S.tierReason)ts.append(h('p','why',S.tierReason))}}
  if(S.built.dose)drawDose();
  if(S.built.robust){const R=robData();R.rows.forEach(r=>{const u=S.ui.rob[r.key];if(!u)return;u.ep.set(r.e);
      const t=h('span','vchip vchip--'+(r.defeated===null?'pending':r.defeated?'held':'broke'),r.defeated===null?'testing':r.defeated?'defeated':'got through');u.tag.replaceWith(t);u.tag=t});
    const s=$('#rob-sum');s.textContent='';const n=h('div','rob-n');n.append(R.rows.some(r=>r.defeated!==null)?String(R.k):'–',h('small',null,'/'),String(R.n||'–'));
    const t=S.trial||{};const ctl=h('div','rob-ctl');ctl.append(h('div','est-k','Control under test'),h('p',null,short(t.fix&&t.fix.label)||'–'));
    s.append(n,h('p','rob-l','adversarial causes defeated'),h('p','rob-d','A cause is defeated when the control holds on every decided seed. Each clip is judged by a critic that never sees the prompt or the arm.'),ctl)}
}

/* ---------------------------------------------------------------- 06 JHA (renders server jha.json; falls back to the same shape built from state) */
function armEv(a){return {arm:a.arm,seed:a.seed,verdict:a.verdict,frames:a.frames,video:a.video||a.url,evidence_frames:a.critic&&a.critic.evidence_frames}}
function stateJ(){const hid=headId(),t=S.trial;
  const hz=S.attacks.map(a=>{const list=setArms('baseline',a.id),e=est(list);const sv=list.filter(x=>x.verdict==='broke').map(x=>(x.critic&&x.critic.severity)||0);const sev=sv.length?Math.max(...sv):(a.severity_guess||1);
    return {hazard_id:a.id,hazard:hazTitle(a),trigger:a.trigger,cause:a.cause_prompt,pin:a.pin,p:e.p,lo:e.lo,hi:e.hi,k:e.k,n:e.n,severity:sev,risk:(e.p||0)*sev,evidence:list.map(armEv)}});
  hz.sort((x,y)=>y.risk-x.risk||(y.p||0)-(x.p||0));hz.forEach((r,i)=>r.rank=i+1);
  const ctl=[];const add=(tr,set,tier,reason)=>{if(!tr||!tr.fix)return;const p=est(setArms('placebo',hid)),f=est(setArms(set,hid)),d=p.n&&f.n?UI.diffCI(p,f):null;
    ctl.push({hazard_id:hid,role:tr.role||set,control:tr.fix.label,kind:tr.fix.kind,control_class:tr.control_class||tr.fix.control_class,changed_fact:tr.fix.changed_fact,user_supplied:set==='userfix',placebo:tr.placebo&&tr.placebo.label,
      p_fail_fix:f.p,p_fail_placebo:p.p,effect:d&&d.d,effect_ci:d?[d.lo,d.hi]:[null,null],tier,reason,evidence:{baseline:setArms('baseline',hid).map(armEv),placebo:setArms('placebo',hid).map(armEv),fix:setArms(set,hid).map(armEv)}})};
  add(t,'fix',S.tier,S.tierReason);add(S.userTrial,'userfix',S.userTier);
  const judged=Object.values(S.arms).filter(a=>live(a)&&a.verdict);const lab=a=>a.pan2_label&&typeof a.pan2_label==='object'?a.pan2_label.label:a.pan2_label;
  const cap=judged.filter(a=>['broke','held'].includes(lab(a))&&['broke','held'].includes(a.verdict));const R=robData();const D=doseData();
  return {task:S.scene,domain:S.domain,generated:new Date(Date.now()-new Date().getTimezoneOffset()*6e4).toISOString().slice(0,16).replace('T',' '),hazards:hz,controls:ctl,clips:nClips(),
    dose_response:S.srv.dose||(arms(a=>kindOf(a)==='dose').length?{text:doseSentence(D)}:null),robustness:S.srv.robust||(R.n?{defeated:R.k,n:R.n}:null),
    evaluation:{clips:judged.length,caption_vs_video:{n:cap.length,disagree:cap.filter(a=>lab(a)!==a.verdict).length},artifacts:judged.filter(a=>a.critic&&a.critic.artifact).length,unclear:judged.filter(a=>a.verdict==='unclear').length}}}
function thumb(ev,pin,label){const fr=(ev&&ev.frames)||[];const ef8=evFrame(ev);if(!fr.length&&!ef8)return null;let i=ev.evidence_frames&&ev.evidence_frames.length?ev.evidence_frames[ev.evidence_frames.length-1]:fr.length-2;i=Math.min(fr.length-1,Math.max(0,i|0));
  const t=h('i',ev.verdict||'');t.style.backgroundImage='url("'+(ef8||fr[i])+'")';if(pin&&pin.x!=null)t.style.backgroundPosition=(pin.x*100)+'% '+(pin.y*100)+'%';else t.style.backgroundSize='cover';
  t.append(h('em',null,(label?label+' · ':'')+(VTXT[ev.verdict]||'no verdict')));return t}
function pick(list,v){list=list||[];return list.find(e=>e.verdict===v&&(e.video||(e.frames&&e.frames.length)))||list.find(e=>e.video||(e.frames&&e.frames.length))}
function buildJHA(){
  const J=S.jha||stateJ(),sh=$('#sheet');sh.textContent='';sh.className='sheet';
  const top=h('div','sh-top');const tl=h('div');tl.append(h('h2','sh-title','Job Hazard Analysis'),h('p','sh-sub','Counterfactual simulation record · run '+S.id));
  const fl=h('dl','sh-fields');const K=S.K||Math.max(0,...S.attacks.map(a=>(a._est&&a._est.total)||0));
  [['Job / task',J.task||J.job_task||S.scene||'–'],['Work area',J.domain||J.work_area||S.domain||'–'],['Method','PAN 2 world model · '+(J.clips||nClips())+' clips · K = '+(K||'–')+' seeds per arm · blind critic · Wilson 95% intervals'],['Generated',J.generated||new Date().toISOString().slice(0,10)]].forEach(([k,v])=>{const d=h('div');d.append(h('dt',null,k),h('dd',null,String(v)));fl.append(d)});
  const act=h('div','sh-act');const ex=h('button','btn btn--solid','Export HTML');ex.type='button';ex.onclick=()=>exportJHA(false);
  const pr=h('button','btn','Print / PDF');pr.type='button';pr.onclick=()=>exportJHA(true);
  const js=h('a','btn','JSON');js.href=FIXTURE?'/stage/fixture/jha.json':((S.report&&typeof S.report.jha==='string'&&S.report.jha)||'/runs/'+S.id+'/jha.json');js.target='_blank';act.append(ex,pr,js);
  top.append(tl,fl,act);
  const tb=h('table','jha');const cg=h('colgroup');[46,366,214,96,300,190,180,0].forEach(w=>{const c=h('col');if(w)c.style.width=w+'px';cg.append(c)});tb.append(cg);
  const hr=h('tr');['#','Hazard and initiating event','P(failure), 95% CI','Severity · risk','Control · hierarchy class','Effect vs placebo','Verdict','Evidence (2× at the pin)'].forEach(x=>hr.append(h('th',null,x)));tb.append(hr);
  const hz=(J.hazards||[]).slice().sort((a,b)=>(a.rank||99)-(b.rank||99));let nrows=0;
  hz.forEach(r=>{const a=S.attacks.find(x=>x.id===r.hazard_id)||{};const pin=r.pin||a.pin;const ctls=(J.controls||[]).filter(c=>c.hazard_id===r.hazard_id);
    (ctls.length?ctls:[null]).forEach((c,ci)=>{const tr=h('tr');nrows++;
      if(ci===0){const n=h('td','n',String(r.rank||''));const hzc=h('td','hz');hzc.append(h('b',null,r.hazard||a.hazard||r.target||hazTitle(a)),h('span',null,r.trigger||a.trigger||r.cause||''));
        const p=h('td','p');if(r.p!=null){p.append(h('b',null,f2(r.p)),h('small',null,f2(r.lo)+' – '+f2(r.hi)+' · '+r.k+'/'+r.n+' seeds'),UI.ciBar(r,{tone:'fail',axis:false}))}else p.append(h('span','none','not measured'));
        const sv=h('td','sv');sv.append(h('b',null,r.severity!=null?String(r.severity):'–'),h('small',null,r.risk!=null?'risk '+f2(+r.risk).replace(/^\./,'0.'):''));
        [n,hzc,p,sv].forEach(td=>{if(ctls.length>1)td.rowSpan=ctls.length;tr.append(td)})}
      const ctl=h('td','ctl'),fx=h('td','fx'),vd=h('td','vd'),ev=h('td');const evd=h('div','ev');ev.append(evd);
      if(c){const cls=c.control_class||HIER[String(c.kind).toLowerCase()]||c.kind||'';ctl.append(h('b',null,short(c.control)));if(cls)ctl.append(h('span','cls',cls));if(c.user_supplied)ctl.append(h('span','cls','judge-supplied'));ctl.append(h('span','d','“'+(c.changed_fact||'')+'”'));
        if(c.effect!=null){const ci2=c.effect_ci||[];fx.append(h('b',null,(c.effect>0?'−':c.effect<0?'+':'')+f2(Math.abs(c.effect))),h('small',null,'P(failure) '+f2(c.p_fail_placebo)+' → '+f2(c.p_fail_fix)),h('small',null,ci2[0]!=null?'95% CI '+f2(ci2[0])+' – '+f2(ci2[1]):''))}else fx.append(h('span','none','not measured'));
        const tier=TIER(c.tier);if(tier&&UI.STAMP_TEXT[tier])vd.append(UI.stamp(tier,{land:false}));else vd.append(h('span','none',tier||'–'));
        const rb=c.robustness||(ci===0&&J.robustness&&J.robustness.hazard_id===r.hazard_id?J.robustness:null);if(rb&&rb.n)vd.append(h('small',null,rb.defeated+' of '+rb.n+' adversarial causes defeated'));
        const E=c.evidence||{};[[pick(E.baseline,'broke'),'baseline'],[pick(E.placebo,'broke'),'placebo'],[pick(E.fix,'held'),'fix']].forEach(([e,l])=>{const t=e&&thumb(e,pin,l);if(t)evd.append(t)});
      }else{ctl.append(h('span','none','No control tested in this run.'));fx.append(h('span','none','not measured'));vd.append(h('span','none','–'));
        [pick(r.evidence,'broke'),pick((r.evidence||[]).filter(e=>e.verdict!=='broke'),'held')].filter((e,i,arr)=>e&&arr.indexOf(e)===i).forEach(e=>{const t=thumb(e,pin,'seed '+e.seed);if(t)evd.append(t)})}
      tr.append(ctl,fx,vd,ev);tb.append(tr)})});
  if(nrows>3)sh.classList.add('dense');
  const E=J.evaluation||{},cv=E.caption_vs_video||{},rb=J.robustness,dr=J.dose_response;const strip=h('div','sh-eval');
  const tile=(k,v,sub)=>{const d=h('div');d.append(h('dt',null,k),h('dd',null,String(v)));if(sub)d.append(h('small',null,sub));strip.append(d)};
  tile('Clips judged',E.clips!=null?E.clips:nClips(),'blind to prompt, caption and arm');
  tile('Unclear, excluded',E.unclear!=null?E.unclear:'–','never counted as held');
  tile('Caption vs video',cv.n?cv.disagree+' of '+cv.n:'–','PAN 2\'s own caption disagreed with its video');
  tile('Artifact flags',E.artifacts!=null?E.artifacts:'–','raised by the critic');
  if(E.critics&&(E.critics.kappa!=null||E.critics.k!=null))tile('Critic agreement κ',f2(E.critics.kappa!=null?E.critics.kappa:E.critics.k),'two blind critics');
  if(rb&&rb.n)tile('Adversarial causes',rb.defeated+' of '+rb.n,'defeated by the control');
  if(dr&&(dr.fix_threshold||dr.text))tile('Dose–response',dr.fix_threshold?'Control '+dr.fix_threshold:dr.text,dr.baseline_threshold?'baseline '+dr.baseline_threshold:'');
  const ft=h('div','sh-foot');const rr=h('div');const untested=hz.filter(r=>!(J.controls||[]).some(c=>c.hazard_id===r.hazard_id)).length;
  rr.append(h('h4',null,'Residual risk'),h('p',null,J.residual_risk||[(dr&&dr.text)||'',(rb&&(rb.text||(rb.n?rb.defeated+' of '+rb.n+' adversarial causes were defeated by the control.':'')))||'',untested?untested+' hazard'+(untested===1?' has':'s have')+' no tested control and remain'+(untested===1?'s':'')+' at the baseline estimate.':''].filter(Boolean).join(' ')||'Not measured in this run.'));
  const lm=h('div');const ul=h('ul');(J.limits&&J.limits.length?J.limits.slice(0,5):['Simulated outcomes from a video world model (PAN 2), not observations.','Verdicts are labelled by an AI critic from six frames; unclear clips are excluded from n.','Small samples: intervals are wide by design and reported as such.','Not a safety certification or a substitute for a competent person\'s assessment.']).forEach(x=>ul.append(h('li',null,x)));
  lm.append(h('h4',null,'Limits'),ul);ft.append(rr,lm);
  sh.append(top,tb,strip,ft);S.built.jha=true;
}
async function loadJHA(){const g=gen;if(S.jha||FIXTURE)return;const u=FIXTURE?'/stage/fixture/jha.json':((S.report&&typeof S.report.jha==='string'&&S.report.jha)||'/runs/'+S.id+'/jha.json');
  const j=await EV.getJSON(u);if(g!==gen||!j||!Array.isArray(j.hazards))return;S.jha=j;if(S.built.jha)buildJHA()}
function exportJHA(print){const sh=$('#sheet').cloneNode(true);sh.querySelectorAll('.sh-act').forEach(e=>e.remove());const o=location.origin;
  const ink=document.getElementById('m-ink');const svg=ink?ink.closest('svg').outerHTML:'';
  const html='<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Job Hazard Analysis · '+S.id+'</title><base href="'+o+'/">'
    +['/shared/tokens.css','/shared/components.css','/stage/stage.css'].map(u=>'<link rel="stylesheet" href="'+o+u+'">').join('')
    +'<style>html,body{height:auto;overflow:auto;background:#F2EEE6}body{padding:0;margin:0}.sheet{min-height:0;width:1872px;margin:0 auto}@page{size:A3 landscape;margin:8mm}@media print{.sheet{width:auto}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style></head><body>'
    +svg+sh.outerHTML+(print?'<script>addEventListener("load",()=>setTimeout(()=>print(),600))<\/script>':'')+'</body></html>';
  const url=URL.createObjectURL(new Blob([html],{type:'text/html'}));
  if(print){window.open(url,'_blank')}else{const a=h('a');a.href=url;a.download='jha-'+S.id+'.html';document.body.append(a);a.click();a.remove()}
  setTimeout(()=>URL.revokeObjectURL(url),60000)}

/* ---------------------------------------------------------------- director: which screen is on, and for how long */
const BUILD={hazards:buildHazards,seeds:buildSeeds,cf:buildCF,dose:buildDose,robust:buildRobust,jha:()=>{buildJHA();loadJHA()}};
function go(name){const i=IDX(name);if(i<0||i<=IDX(cur()))return;BUILD[name]();show(name);S.mark.upd[name]=S.mark.screen=now()}
function hasContent(s){switch(s){case 'hazards':return !!S.photo;case 'seeds':return arms(a=>kindOf(a)==='baseline').length>0;case 'cf':return !!S.trial;
  case 'dose':return !!S.tier&&arms(a=>kindOf(a)==='dose').length>0;case 'robust':return !!S.tier&&arms(a=>kindOf(a)==='adv').length>0;case 'jha':return !!(S.report||S.done)}return false}
function complete(s){const end=!!(S.report||S.done);switch(s){case 'hazards':return hasContent('seeds')||end;case 'seeds':return !!S.trial||end;
  case 'cf':return (!!S.tier&&(!S.userTrial||!!S.userTier))||end;case 'dose':return !!S.srv.dose||hasContent('robust')||end;case 'robust':return end}return false}
function nextScreen(){const i=IDX(cur());for(let j=i+1;j<SCREENS.length;j++){const s=SCREENS[j];if(hasContent(s))return s;
  if(!(S.report||S.done||(s==='dose'&&S.tier&&arms(a=>kindOf(a)==='adv').length)))return null}return null}
function direct(force){ if(!S||instant||S.failed&&!force)return false;if(held&&!force)return false;const c=cur();if(IDX(c)<0||c==='jha')return false;
  const nx=nextScreen();if(!nx)return false;
  if(!force){if(!complete(c))return false;const dw=S.catchN>0?350:c==='hazards'?P.pinsMin:c==='cf'?(TIER(S.tier)==='refuted'&&!S.done&&!S.report?14000:P.afterTier):P.dwell;
    if(until(S.mark.upd[c]||S.mark.screen,dw)>0)return false}
  go(nx);return true}
setInterval(()=>direct(false),200);

/* ---------------------------------------------------------------- reducer */
function evScreen(ev){const d=ev.data||{};const role=k=>({baseline:'seeds',placebo:'cf',fix:'cf',userfix:'cf',dose:'dose',adv:'robust'}[k]||null);
  switch(ev.type){
    case 'scene':case 'attacks':return 'hazards';
    case 'clip_ready':case 'verdict':return role(kindOf(Object.assign({},S.arms[d.arm],d)));
    case 'estimate':return role(kindOf({role:d.arm||d.role}));
    case 'hazards':case 'headline':case 'fix':return 'seeds';
    case 'effect':case 'tier':return 'cf';
    case 'dose':return 'dose';case 'robustness':return 'robust';
  }return null}
const GATED={seeds:1,cf:1};
function n1(arm){const a=attackOf(arm);return a?S.attacks.indexOf(a)+1:''}
function apply(ev){
  const d=ev.data||{},m=S.mark;const sc=evScreen(ev);
  switch(ev.type){
    case 'scene':S.photo=d.photo||S.photo;S.K=d.K||d.k||S.K;go('hazards');log('photo received · 1248 × 704 · identifying hazards');break;
    case 'attacks':S.scene=d.scene;S.domain=d.domain;S.attacks=d.attacks||[];S.K=d.K||d.k||S.K;
      if(d.harder){Object.values(S.arms).forEach(a=>{if(kindOf(a)==='baseline')a.superseded=true})}
      if(cur()==='idle')go('hazards');else if(S.built.hazards)buildHazards();if(S.built.seeds){S.cells={};buildSeeds()}
      log(S.attacks.length+' hazards identified · cause-only prompts linted · K = '+(S.K||3)+' seeds each');break;
    case 'wave':(d.arms||[]).forEach(a=>{norm(a);const old=S.arms[a.arm];if(old&&old.seed!==a.seed&&old.verdict){old.superseded=true;(S.cells[a.arm]||[]).forEach(c=>c.el.remove());delete S.cells[a.arm]}
        S.arms[a.arm]=Object.assign({wave:d.n,status:'pending'},a)});
      (d.arms||[]).forEach(a=>place(S.arms[a.arm]));refresh();log('wave '+(d.n||'')+' · '+String(d.kind||'render').replace(/_/g,' ')+' · '+(d.arms||[]).length+' clips submitted to PAN 2');break;
    case 'clip_ready':{norm(d);const arm=S.arms[d.arm]=Object.assign(S.arms[d.arm]||{},d,{status:'ready'});m.clip[d.arm]=now();
      place(arm);(S.cells[arm.arm]||[]).forEach(c=>updateCell(c,arm));refresh();
      log('clip ready · '+String(arm.role).replace(/_/g,' ')+' · hazard '+n1(arm)+' · seed '+arm.seed+(arm.latency_s?' · '+Number(arm.latency_s).toFixed(1)+' s':'')+(arm.cached?' · cached':''));break}
    case 'verdict':{norm(d);const arm=S.arms[d.arm]=Object.assign(S.arms[d.arm]||{arm:d.arm,role:d.role,attack_id:d.attack_id,seed:d.seed,level:d.level},{critic:d.critic,verdict:d.verdict||(d.critic&&d.critic.verdict),pan2_label:d.pan2_label,status:'judged'});
      place(arm);(S.cells[arm.arm]||[]).forEach(c=>updateCell(c,arm));refresh();const c=arm.critic||{};
      log('critic · '+String(arm.role).replace(/_/g,' ')+' · seed '+arm.seed+' · '+String(VTXT[arm.verdict]||arm.verdict).toUpperCase()+(c.confidence!=null?' · confidence '+Number(c.confidence).toFixed(2):''));break}
    case 'estimate':break;                                            // recomputed locally from verdicts
    case 'hazards':S.ranking=d.ranking;break;
    case 'headline':S.headline=d.hazard_id||d.attack_id;refresh();{const i=S.attacks.findIndex(a=>a.id===S.headline);log('headline hazard: '+(i+1)+' · highest P(failure) × severity · requesting a control')}break;
    case 'fix':d.attack_id=d.hazard_id||d.attack_id;
      if(d.role==='userfix'){S.userTrial=d;addUserRow();log('judge\'s control under test: '+short(d.fix&&d.fix.label));break}
      S.trial=d;S.headline=S.headline||d.attack_id;S.tier=null;S.tierReason=null;S.srv.effect=null;
      if(S.built.cf){Object.keys(S.cells).forEach(k=>{S.cells[k]=S.cells[k].filter(c=>!c.cont.closest('#s-cf'))});buildCF()}
      log('control proposed: '+short(d.fix&&d.fix.label)+' · placebo: '+short(d.placebo&&d.placebo.label));break;
    case 'effect':if(d.fix_role==='userfix'){S.srv.userEffect=d;break}S.srv.effect=d;refresh();break;
    case 'tier':if(d.role==='userfix'){S.userTier=d.tier;refresh();log('judge\'s control: '+String(TIER(d.tier)).toUpperCase()+(d.reason?' · '+d.reason:''));break}
      S.tier=d.tier;S.tierReason=d.reason;refresh();log('counterfactual verdict: '+String(TIER(d.tier)).toUpperCase()+(d.reason?' · '+d.reason:''));break;
    case 'dose':if(d.summary||d.levels){S.srv.dose=d;refresh();log('dose–response · '+(d.text||''))}break;
    case 'robustness':S.srv.robust=d;refresh();if(d.text&&!robData().pending)log('robustness · '+d.text);break;
    case 'userfix':log('judge\'s control received: '+(d.text||''));break;
    case 'report_ready':S.report=d;if(!S.tier&&d.tier){S.tier=d.tier;refresh()}loadJHA();log('Job Hazard Analysis filed · '+nClips()+' clips · export ready');break;
    case 'error':if(d.arm&&S.arms[d.arm]){S.arms[d.arm].status='error';(S.cells[d.arm]||[]).forEach(c=>updateCell(c,S.arms[d.arm]));refresh();log('render error · '+d.arm+' · excluded from the estimate')}
      else err('error'+(d.where?' in '+d.where:'')+': '+(d.message||''));break;
    case 'done':if(d.status==='error'){S.failed=true;log('run stopped with an error · press R for the recorded run');break}
      if(!S.tier&&S.cf){const t=tierCalc(S.cf.b,S.cf.p,S.cf.f);if(t){S.tier=t;refresh()}}S.done=true;break;
  }
  if(sc)m.upd[sc]=now();if(S.catchN>0)S.catchN--;
}

/* ---------------------------------------------------------------- queue (gated so a screen is on before its results land) */
const Q=[];let pumping=false;
function enqueue(ev,g){if(g!==gen)return;Q.push(ev);pump()}
async function pump(){ if(pumping)return;pumping=true;const g=gen;
  try{ while(Q.length&&g===gen){ const ev=Q[0];
      if(!instant){const need=evScreen(ev);if(GATED[need]&&IDX(cur())>=0){const t0=now();
          while(g===gen&&IDX(cur())<IDX(need)){if(now()-t0>(P.pinsMin+P.dwell*2)/SPEED){go(need);break}await wait(100)} if(g!==gen)break}}
      Q.shift();try{apply(ev)}catch(e){console.error('apply',ev.type,e)} } }
  finally{pumping=false;if(g!==gen&&Q.length)pump()} }

/* ---------------------------------------------------------------- run control */
function reset(id){gen++;Q.length=0;held=false;instant=false;if(sub){sub.close();sub=null}if(S)S.timers.forEach(clearTimeout);S=fresh(id);line.clear();err();
  ['#seed-rows','#cf-rows','#cf-diff','#cf-effect','#cf-tier','#dose-grid','#dose-svg','#dose-thr','#rob-sum','#rob-rows','#sheet','#haz-list'].forEach(s=>{$(s).textContent=''});
  document.querySelectorAll('#haz-fig .pin').forEach(p=>p.remove());document.body.dataset.screen='idle'}
function fixUrls(run,base){const f=u=>(typeof u==='string'&&u&&!/^(\/|https?:|data:)/.test(u))?base+u:u;
  const walk=o=>{if(!o||typeof o!=='object')return;for(const k in o){const v=o[k];
    if(['photo','photo_orig','video','url','last_frame'].includes(k))o[k]=f(v);else if(k==='frames'&&Array.isArray(v))o[k]=v.map(f);else walk(v)}};walk(run);return run}
function playRun(run,m,catchup){reset(run.id);setMode(m);lastRunId=run.id;const g=gen;const evs=run.events||[];S.K=run.K||null;
  if(AT){instant=true;evs.forEach(ev=>enqueue(ev,g));instant=false;held=true;if(S.photo){go(IDX(AT)>=0?AT:'jha');setTimeout(resync,400)}}
  else if(catchup){S.catchN=evs.length;evs.forEach(ev=>enqueue(ev,g))}
  else{let t=0,prev=null;evs.forEach(ev=>{const gap=prev?Math.min(P.maxGap,Math.max(MIN_GAP[ev.type]!=null?MIN_GAP[ev.type]:150,((ev.t||0)-(prev.t||0))*1000)):0;t+=gap/SPEED;prev=ev;
      S.timers.push(setTimeout(()=>enqueue(ev,g),t))})}
  return evs.length?evs[evs.length-1].seq:-1}
async function startRun(id,m){const run=await EV.loadRun(id);if(!run){err('run '+id+' not found');return false}
  const isLive=m==='live'&&!['done','error'].includes(run.status);const last=playRun(run,isLive?'live':'replay',isLive);const g=gen;
  if(isLive)sub=EV.subscribe(id,ev=>enqueue(ev,g),{afterSeq:last==null?-1:last});return true}
async function startFixture(){const run=await EV.getJSON('/stage/fixture/run.json');if(!run){err('fixture missing');return}playRun(fixUrls(run,'/stage/fixture/'),'fixture')}
function goIdle(){reset(null);S=null;setMode('idle');$('#exhibit').textContent='counterfactual risk analysis on PAN 2'}
async function replayFallback(){ // R: the recorded run of the same room, else the last run again, else the fixture
  if(FIXTURE)return startFixture();
  const c=await EV.current();const id=(c&&(c.fallback_run||c.last_done))||fallbackId||lastRunId;
  if(!id||!(await startRun(id,'replay')))startFixture()}

/* ---------------------------------------------------------------- idle: QR, heroes, queue, polling */
let heroes=[{id:'construction',label:'Construction scaffold'},{id:'warehouse',label:'Warehouse aisle'}];
function renderHeroes(){const box=$('#heroes');box.textContent='';heroes.slice(0,9).forEach((x,i)=>{const b=h('button','hero'+(x.run_id?' cached':''));b.type='button';
  b.append(h('kbd',null,i+1),h('span',null,x.label||x.id||('Scene '+(i+1))));b.onclick=()=>startHero(i);box.append(b)})}
async function startHero(i){const x=heroes[i];if(!x)return;if(FIXTURE)return startFixture();
  try{const r=await fetch('/api/stage/hero',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({hero:x.id})});
    if(r.ok){const j=await r.json();const id=j.run_id||j.id;if(id){seenCurrent=id;return startRun(id,j.replay||j.cached?'replay':'live')}}}catch(e){}
  if(x.run_id)return startRun(x.run_id,'replay');err('scene "'+(x.label||x.id)+'" is not available')}
function qrPlaceholder(){const c=$('#qr-ph');c.hidden=false;$('#qr').hidden=true;const x=c.getContext('2d'),n=29;x.fillStyle='#fff';x.fillRect(0,0,n,n);x.fillStyle='#0D0D0F';
  let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;for(let i=0;i<n;i++)for(let j=0;j<n;j++)if(rnd()>.52)x.fillRect(i,j,1,1);
  [[0,0],[n-7,0],[0,n-7]].forEach(([a,b])=>{x.fillStyle='#fff';x.fillRect(a-1,b-1,9,9);x.fillStyle='#0D0D0F';x.fillRect(a,b,7,7);x.fillStyle='#fff';x.fillRect(a+1,b+1,5,5);x.fillStyle='#0D0D0F';x.fillRect(a+2,b+2,3,3)});
  $('#qr-url').textContent='QR not generated yet · open '+location.host+'/m'}
function initQR(){const img=$('#qr');$('#qr-url').textContent=location.host+'/m';
  const srcs=['/m/qr.png?'+Date.now(),'/api/qr'];let i=0;img.onerror=()=>{i++;if(i<srcs.length)img.src=srcs[i];else qrPlaceholder()};img.src=srcs[0]}
function applyStageInfo(c){ if(!c)return;
  const url=c.public_url;if(url){const u=String(url).replace(/^https?:\/\//,'').replace(/\/$/,'');$('#qr-url').textContent=/\/m$/.test(u)?u:u+'/m'}
  if(Array.isArray(c.heroes)&&c.heroes.length){const sig=JSON.stringify(c.heroes);if(sig!==renderHeroes.sig){renderHeroes.sig=sig;heroes=c.heroes.map(x=>typeof x==='string'?{id:x,label:x}:x).filter(x=>x.run_id&&x.id!=='lab');renderHeroes()}}
  fallbackId=c.fallback_run||fallbackId;
  const n=c.counter,el=$('#counter');if(n&&n.futures){fetch('/report/metrics.json?'+Date.now()).then(r=>r.json()).then(m=>{const v=m.verified||{};el.hidden=false;el.textContent='';el.append(h('b',null,String(m.clips||n.futures)),' clips simulated and judged. ',h('b',null,String(v.k||0)),' of '+(v.n||0)+' broken hazards verified (same count as the report).')}).catch(()=>{})}
  const q=c.queue||[],qe=$('#queue');if(q.length>1){qe.hidden=false;qe.textContent='Queued: '+(q.length-1)+(q.length===2?' photo':' photos')}else qe.hidden=true}
let seenCurrent;
async function poll(){ if(FIXTURE||qs.get('run')||qs.get('sse'))return;
  const c=await EV.current();applyStageInfo(c);const id=c&&(c.run_id||c.current||c.id);
  // a live run keeps the stage until its JHA has been up for a while; a queued photo waits its turn
  const busy=S&&mode==='live'&&S.photo&&!S.failed&&(cur()!=='jha'||until(S.mark.screen,15000)>0);
  if(id&&id!==seenCurrent&&!busy){const first=seenCurrent===undefined;seenCurrent=id;
    if(!(first&&['done','error'].includes(c.status)))await startRun(id,'live')}        // a run that ended before this page opened stays off the stage
  setTimeout(poll,1500)}

/* ---------------------------------------------------------------- input */
addEventListener('keydown',e=>{
  if(e.target&&e.target.tagName==='INPUT')return;if(e.metaKey||e.ctrlKey||e.altKey)return;const k=e.key;
  if(k==='r'||k==='R')replayFallback();
  else if(k==='f'||k==='F'){if(document.fullscreenElement)document.exitFullscreen();else document.documentElement.requestFullscreen().catch(()=>{})}
  else if(k==='z'||k==='Z'){zoomAll=!zoomAll;document.querySelectorAll('.vid.zoomable').forEach(v=>v.classList.toggle('zoom',zoomAll))}
  else if(k==='ArrowRight'||k==='n'||k==='N'){if(S)direct(true)}
  else if((k==='u'||k==='U')&&S&&S.id&&mode==='live'){const v=prompt('Judge\'s control for the headline hazard (one changed fact):');
    if(v&&v.trim())fetch('/api/runs/'+S.id+'/userfix',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({text:v.trim()})}).then(r=>log(r.ok?'judge\'s control queued: '+v.trim():'judge\'s control was not accepted')).catch(()=>{})}
  else if(k==='Escape')goIdle();
  else if(/^[1-9]$/.test(k))startHero(+k-1);
  else return;e.preventDefault()});

/* ---------------------------------------------------------------- boot */
renderHeroes();initQR();setMode('idle');
if(FIXTURE&&(AT||qs.get('auto')==='1'))startFixture();
else if(qs.get('run'))startRun(qs.get('run'),'replay');
else if(qs.get('sse')){reset(qs.get('sse'));setMode('replay');lastRunId=S.id;const g=gen;sub=EV.subscribe(S.id,ev=>enqueue(ev,g),{query:'?replay=1&speed='+SPEED})}   // server-side replay over SSE: exercises the live path
else poll();
window.MurphyStage={startRun,startFixture,goIdle,get state(){return S}};
})();
