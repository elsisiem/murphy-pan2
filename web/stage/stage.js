/* MURPHY stage (v3) — web/stage/stage.js (L3). Plain JS, no build.
   Modes:  /stage/            live: polls /api/stage/current, replays run.json events, then follows SSE
           /stage/?run=<id>   replay a run from /api/runs/<id> (REPLAY badge)
           /stage/?fixture=1  replay web/stage/fixture/run.json (FIXTURE badge, no server needed)
   Extras: &speed=4 (faster pacing) · &at=<screen> (jump to a fully populated screen and hold) · &zoom=0
   Keys:   R replay fallback · F fullscreen · Z zoom · 1-9 hero scenes · → next · Esc idle
   Every estimate on screen is recomputed here from per-clip verdicts (Wilson 95%); server
   `estimate` / `effect` / `tier` / `dose` / `robustness` events override when they arrive.          */
(function(){
'use strict';
const UI=window.MurphyUI, EV=window.MurphyEvents, h=UI.h, f2=UI.f2;
const $=s=>document.querySelector(s);
const qs=new URLSearchParams(location.search);
const SPEED=Math.max(.25,parseFloat(qs.get('speed'))||1);
const AT=qs.get('at');
const FIXTURE=qs.get('fixture')==='1';
const SCREENS=['hazards','seeds','cf','dose','robust','jha'];
const LEVELS=['light','moderate','severe'];
const P={scanMin:3200,pinsMin:5600,clipGap:220,clipMin:2600,verdictGap:420,dwell:5200,afterTier:3500};
const HIER={position:'Elimination',elimination:'Elimination',substitution:'Substitution',attachment:'Engineering',barrier:'Engineering',engineering:'Engineering',administrative:'Administrative'};

/* ---------------------------------------------------------------- fit 1920x1080 */
function fit(){const s=Math.min(innerWidth/1920,innerHeight/1080);
  $('#fit').style.transform='translate('+((innerWidth-1920*s)/2)+'px,'+((innerHeight-1080*s)/2)+'px) scale('+s+')'}
addEventListener('resize',fit);fit();UI.injectInk();

/* ---------------------------------------------------------------- state */
let S=null,gen=0,sub=null,instant=false,held=false,skipWait=null,mode='idle';
let zoomAll=qs.get('zoom')!=='0';
let lastRunId=null,fallbackId=null;
const line=UI.typer($('#line'),{cps:70});

function fresh(id){return {id,photo:null,scene:null,domain:null,attacks:[],arms:{},headline:null,trial:null,tier:null,tierReason:null,
  srv:{est:{},effect:null,dose:null,robust:null,report:null},jha:null,cells:{},built:{},ui:{},mark:{clip:{}},t0:performance.now(),done:false}}
const now=()=>performance.now();
const sleep=ms=>new Promise(res=>{if(instant||ms<=0)return res();const t=setTimeout(done,ms/SPEED);function done(){clearTimeout(t);if(skipWait===done)skipWait=null;res()}skipWait=done});
const until=(t0,min)=>t0?Math.max(0,t0+min/SPEED-now())*SPEED:0;
const cur=()=>document.body.dataset.screen;

/* ---------------------------------------------------------------- arms → sets → estimates */
function kindOf(a){const r=String(a.role||'').toLowerCase();
  if(a.level||/^dose|sweep/.test(r))return 'dose';
  if(/^(escalate|flank|adv|reattack|adversar)/.test(r))return 'adv';
  if(r==='hazard'||r==='baseline')return 'baseline';
  if(r==='placebo')return 'placebo';
  if(/^(fix|reseed|seed3|userfix)/.test(r))return 'fix';
  return r||'baseline'}
function doseBase(a){const b=String(a.base||a.condition||a.on||a.variant||a.arm_of||'').toLowerCase();if(/fix/.test(b))return 'fix';if(/base|hazard/.test(b))return 'baseline';
  return /fix/.test(String(a.arm)+' '+String(a.role))?'fix':'baseline'}
function advKey(a){return String(a.cause_id||(a.attack&&a.attack.id)||a.kind||a.group||(a.attack_id&&/_/.test(a.attack_id)?a.attack_id:a.role))}
const live=a=>a&&!a.superseded;
function arms(pred){return Object.values(S.arms).filter(a=>live(a)&&pred(a)).sort((a,b)=>(a.seed||0)-(b.seed||0))}
function headId(){return S.headline||(S.trial&&S.trial.attack_id)||null}
function sameAtk(a,id){return !id||a.attack_id===id||String(a.attack_id||'').indexOf(id+'_')===0}
function setArms(set,atk){return arms(a=>kindOf(a)===set&&(set==='baseline'?a.attack_id===atk:sameAtk(a,atk)))}
function est(list){const k=list.filter(a=>a.verdict==='broke').length,n=list.filter(a=>a.verdict==='broke'||a.verdict==='held').length;
  const e=UI.wilson(k,n);e.unclear=list.filter(a=>a.verdict==='unclear').length;e.total=list.length;e.pending=list.filter(a=>!a.verdict).length;return e}
function srvEst(key,e){const s=S.srv.est[key];if(s&&s.n!=null&&s.k!=null&&s.n>=e.n&&!e.pending){const w=UI.wilson(s.k,s.n);return Object.assign(e,w,{lo:s.lo!=null?s.lo:w.lo,hi:s.hi!=null?s.hi:w.hi})}return e}
function attackOf(arm){if(!arm)return null;return S.attacks.find(a=>a.id===arm.attack_id)||S.attacks.find(a=>arm.attack_id&&String(arm.attack_id).indexOf(a.id)===0)||S.attacks.find(a=>a.id===headId())||null}
function pinOf(arm){const a=attackOf(arm);return a&&a.pin&&a.pin.x!=null?a.pin:null}
function hazTitle(a){return a.hazard||a.title||a.target||a.watch||a.law||''}
function tierCalc(b,p,f){ if(!b||!p||!f||b.pending||p.pending||f.pending||!p.n||!f.n)return null;
  const d=UI.diffCI(p,f);if(f.hi<p.lo||(d.d>=2/3&&b.n&&b.k===b.n))return 'verified';if(d.d<=0&&f.k>0)return 'refuted';return 'inconclusive'}
const TIER=t=>({broken:'refuted'}[t]||t);

/* ---------------------------------------------------------------- chrome */
function show(name){
  if(cur()===name)return;document.body.dataset.screen=name;
  const j=SCREENS.indexOf(name);document.querySelectorAll('#rail li').forEach(li=>{const i=SCREENS.indexOf(li.dataset.p);li.classList.toggle('on',i===j);li.classList.toggle('done',j>=0&&i<j)});
  document.querySelectorAll('.screen video').forEach(v=>{if(v.closest('.screen').id==='s-'+name){if(v.dataset.ready)v.play().catch(()=>{})}else v.pause()});
  if(S)S.mark.screen=S.mark.update=now();resync();
}
function resync(){document.querySelectorAll('#s-'+cur()+' video').forEach(v=>{if(v.dataset.ready){try{v.currentTime=0}catch(e){}v.play().catch(()=>{})}})}
function setMode(m){mode=m;const b=$('#mode');b.hidden=m==='idle';
  if(m==='live'){b.textContent='LIVE';b.className='badge badge--live'}else if(m==='replay'){b.textContent='REPLAY';b.className='badge'}
  else if(m==='fixture'){b.textContent='FIXTURE REPLAY';b.className='badge badge--grey'}}
function log(t){if(instant)line.set(t);else line.say(t)}
function err(msg){let e=$('#err');if(!msg){if(e)e.remove();return}
  if(!e){e=h('div');e.id='err';$('#stage').append(e)}e.textContent=msg;clearTimeout(err.t);err.t=setTimeout(()=>e.remove(),9000)}
setInterval(()=>{const c=$('#clock');if(!S||mode==='idle'){c.textContent='';return}if(S.done)return;const s=Math.floor((now()-S.t0)/1000);
  const n=Object.values(S.arms).filter(a=>live(a)&&a.video).length;c.textContent='T+'+String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')+(n?' · '+n+' clips':'')},500);

/* ---------------------------------------------------------------- clip cells */
function makeVid(arm){
  const v=h('div','vid');const pin=pinOf(arm);
  const poster=h('img','poster');poster.src=S.photo||'';poster.alt='';
  const video=h('video');video.muted=true;video.playsInline=true;video.loop=true;video.preload='auto';
  const o=pin?(pin.x*100)+'% '+(pin.y*100)+'%':'50% 50%';video.style.transformOrigin=o;poster.style.transformOrigin=o;
  if(pin){v.classList.add('zoomable');if(zoomAll)v.classList.add('zoom')}
  const sim=h('div','sim');sim.append(h('i','sim-dot'),h('span',null,'rendering'));
  v.append(poster,video,sim,h('span','zm','2×'));
  return {el:v,video};
}
function loadVid(V,url){
  if(!url||V.video.dataset.src===url)return;V.video.dataset.src=url;V.video.src=url;
  V.video.addEventListener('loadeddata',()=>{V.el.classList.add('ready');V.video.dataset.ready='1';
    const sc=V.el.closest('.screen');if(sc&&sc.id==='s-'+cur()){V.video.play().catch(()=>{});clearTimeout(resync.t);resync.t=setTimeout(resync,120)}},{once:true});
}
function cellFor(arm,cont,opts={}){
  const list=S.cells[arm.arm]||(S.cells[arm.arm]=[]);let c=list.find(x=>x.cont===cont);if(c)return c;
  const el=h('div','cell');const V=makeVid(arm);const f=h('div','cell-f');const seed=h('span',null,(opts.label?opts.label+' · ':'')+'seed '+(arm.seed!=null?arm.seed:'–'));
  const chip=h('span');f.append(seed,chip);el.append(V.el,f);
  const s=opts.sentence?h('p','cell-s'):null;if(s)el.append(s);
  cont.append(el);c={cont,el,V,chip,s,f};list.push(c);updateCell(c,arm);fitCells(cont);return c;
}
function updateCell(c,arm){
  if(arm.video)loadVid(c.V,arm.video);
  const v=arm.verdict;c.el.classList.remove('broke','held','unclear');if(v)c.el.classList.add(v);
  const chip=UI.vchip(v||(arm.status==='error'?'unclear':'pending'));if(arm.status==='error')chip.textContent='Error';c.chip.replaceWith(chip);c.chip=chip;
  const pl=arm.pan2_label&&typeof arm.pan2_label==='object'?(arm.pan2_label.label||arm.pan2_label.verdict):(arm.pan2_label||arm.caption_label);
  if(v&&pl&&['broke','held'].includes(pl)&&['broke','held'].includes(v)&&pl!==v&&!c.f.querySelector('.lint'))c.chip.before(h('span','lint lint--bad','caption ≠ video'));
  if(c.s)c.s.textContent=(arm.critic&&arm.critic.what_happened)||'';
}
function fitCells(cont){const n=Math.max(cont.children.length,+cont.dataset.k||0,1),max=+cont.dataset.max||330,avail=+cont.dataset.avail||1080;
  cont.style.setProperty('--tw',Math.floor(Math.min(max,(avail-(n-1)*10)/n))+'px')}
function cells(max,avail,k){const c=h('div','cells');c.dataset.max=max;c.dataset.avail=avail;if(k)c.dataset.k=k;return c}
function estPanel(tone,label){const el=h('div','est');const p=h('div','est-p','–');const bar=UI.ciBar(null,{tone});const ci=h('div','est-ci','');const n=h('div','est-n','');
  el.append(h('div','est-k',label||'P(failure)'),p,bar,ci,n);
  return {el,set(e){ if(!e||e.p==null){p.textContent='–';ci.textContent='';n.textContent=e&&e.total?'awaiting '+(e.pending||e.total)+' verdict'+((e.pending||e.total)===1?'':'s'):'';bar.set(null);return}
    p.textContent=f2(e.p);p.append(h('small',null,e.k+' of '+e.n+' failed'));ci.textContent='95% CI  '+f2(e.lo)+' – '+f2(e.hi);
    n.textContent=(e.pending?e.pending+' pending':'n = '+e.n+' seeds')+(e.unclear?' · '+e.unclear+' unclear, excluded':'');bar.set(e)}}}
function lintMark(l){if(!l||l.ok==null)return null;return h('span','lint'+(l.ok?'':' lint--bad'),l.ok?'cause-only':'outcome word')}
function told(prompt,lint,label){const d=h('div','told');const k=h('div','told-k',label||'Told PAN 2');const lm=lintMark(lint);if(lm)k.append(lm);d.append(k,h('p',null,prompt||''));return d}

/* ---------------------------------------------------------------- 01 hazards */
function buildHazards(){
  $('#haz-img').src=S.photo||'';const fig=$('#haz-fig'),list=$('#haz-list');fig.querySelectorAll('.pin').forEach(p=>p.remove());list.textContent='';
  $('#exhibit').textContent=(S.domain?S.domain+' · ':'')+'run '+S.id;
  $('#scene-text').textContent=S.scene||'Photo received. Identifying hazards.';$('#haz-k').textContent=S.attacks.length?S.attacks.length+' found':'';
  S.ui.haz={};const g=gen;
  S.attacks.forEach((a,i)=>{
    const card=h('div','haz');const b=h('div','haz-b');const e=h('p','haz-e');e.append(h('b',null,'Initiating event'),a.trigger||'');
    const s=h('div','haz-s');s.append(h('i','sim-dot'),h('span',null,'queued for simulation'));
    b.append(h('p','haz-t',hazTitle(a)),e,h('p','haz-c',a.cause_prompt||''),s);card.append(h('span','pin-chip',i+1),b);list.append(card);S.ui.haz[a.id]={s};
    const d=instant?0:600*i+300;setTimeout(()=>{if(g!==gen)return;if(a.pin)fig.append(UI.pin(i+1,a.pin,{drop:!instant}));card.classList.add('in')},d/SPEED);
  });
  S.built.hazards=true;
}

/* ---------------------------------------------------------------- 02 seeds */
function buildSeeds(){
  const box=$('#seed-rows');box.textContent='';S.ui.seeds={};
  S.attacks.forEach((a,i)=>{
    const row=h('div','hrow');const info=h('div','rinfo');const hd=h('div','rinfo-h');hd.append(h('span','pin-chip',i+1),h('p','rinfo-t',hazTitle(a)));
    info.append(hd,told(a.cause_prompt,a.lint),h('span','tag','HEADLINE HAZARD'));
    const c=cells(330,1094,S.K||3);const ep=estPanel('fail','P(failure)');
    row.append(info,c,ep.el);box.append(row);S.ui.seeds[a.id]={row,c,ep};
  });
  S.built.seeds=true;Object.values(S.arms).forEach(place);refresh();
}

/* ---------------------------------------------------------------- 03 counterfactual */
function short(s){return String(s||'').replace(/\.$/,'')}
function buildCF(){
  const t=S.trial||{},box=$('#cf-rows');box.textContent='';S.ui.cf={};
  const a=S.attacks.find(x=>x.id===headId())||S.attacks[0]||{};const i=S.attacks.indexOf(a)+1;
  $('#cf-hint').textContent='hazard '+i+' · '+hazTitle(a);
  const from=(t.diff&&t.diff.from)||a.fragile_fact,to=(t.diff&&t.diff.to)||(t.fix&&t.fix.changed_fact),pto=(t.placebo_diff&&t.placebo_diff.to)||(t.placebo&&t.placebo.changed_fact);
  [['baseline','A','Baseline','Nothing changed',from,'fail'],['placebo','B','Placebo',short(t.placebo&&t.placebo.label)||'Irrelevant change',pto,'placebo'],['fix','C','Fix',short(t.fix&&t.fix.label)||'Proposed control',to,'ok']].forEach(([set,L,k,title,clause,tone])=>{
    const row=h('div','crow');row.dataset.set=set;const info=h('div');const rk=h('div','rk');rk.append(h('b',null,L),k);
    info.append(rk,h('h3','rt'+(title.length>20?' long':''),title),h('p','rc','“'+(clause||'')+'”'));
    const c=cells(287,1186,S.K||3);const ep=estPanel(tone,'P(failure | '+k.toLowerCase()+')');row.append(info,c,ep.el);box.append(row);S.ui.cf[set]={row,c,ep};
  });
  const d=$('#cf-diff');d.textContent='';const cause=(t.prompts&&t.prompts.hazard)||a.cause_prompt||'';const bk=h('div','band-k','The one clause that changes');const lm=lintMark(a.lint);if(lm)bk.append(lm);
  d.append(bk,UI.diff(cause,from,to,'fix'),h('p','same','Actor, trigger, camera and seeds are byte-identical across the three arms.'));
  const e=$('#cf-effect');e.textContent='';const eff=h('div','eff');const big=h('b',null,'–');const sp=h('span',null,'awaiting verdicts');eff.append(big,sp);
  const bar=UI.ciBar(null,{signed:true,tone:'amber'});e.append(h('div','band-k','Effect = P(failure | placebo) − P(failure | fix)'),eff,bar);
  S.ui.eff={big,sp,bar};$('#cf-tier').textContent='';S.ui.tierShown=null;
  S.built.cf=true;Object.values(S.arms).forEach(place);refresh();
}

/* ---------------------------------------------------------------- 04 dose–response */
function buildDose(){
  const g=$('#dose-grid');g.textContent='';S.ui.dose={slots:{},lv:{}};
  g.append(h('span'));LEVELS.forEach(l=>{const e=h('div','lv',l);const sm=h('small',null,'');e.append(sm);g.append(e);S.ui.dose.lv[l]=sm});
  [['baseline','Baseline'],['fix','With control']].forEach(([b,label])=>{g.append(h('div','rl',label));LEVELS.forEach(l=>{const s=h('div','slot cells');s.dataset.max=400;s.dataset.avail=274;g.append(s);S.ui.dose.slots[b+':'+l]=s})});
  S.built.dose=true;Object.values(S.arms).forEach(place);
  // moderate = the main trial arms when no explicit moderate sweep clips exist
  const hid=headId();[['baseline',setArms('baseline',hid)],['fix',setArms('fix',hid)]].forEach(([b,list])=>{const s=S.ui.dose.slots[b+':moderate'];if(!s.children.length&&list[0])cellFor(list[0],s)});
  refresh();
}
function doseData(){const hid=headId();const out={};
  LEVELS.forEach(l=>{out[l]={};['baseline','fix'].forEach(b=>{let list=arms(a=>kindOf(a)==='dose'&&String(a.level).toLowerCase()===l&&doseBase(a)===b);
    if(!list.length&&l==='moderate')list=setArms(b,hid);out[l][b]=est(list)})});
  const sv=S.srv.dose;if(sv&&Array.isArray(sv.levels))sv.levels.forEach(x=>{const l=String(x.level||x.name||'').toLowerCase();if(!out[l])return;
    ['baseline','fix'].forEach(b=>{const e=x[b];if(e&&e.n!=null&&e.k!=null&&e.n>=out[l][b].n)Object.assign(out[l][b],UI.wilson(e.k,e.n),{pending:0})});
    if(x.verb||x.cause||x.text)out[l].verb=x.verb||x.cause||x.text});
  return out}
function drawDose(){
  const D=doseData(),W=860,H=560,L=70,R=40,T=30,B=70,pw=W-L-R,ph=H-T-B;const X=i=>L+pw*(i+.5)/3,Y=p=>T+ph*(1-p);
  const NS='http://www.w3.org/2000/svg';const el=(t,a,txt)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(txt!=null)e.textContent=txt;return e};
  const svg=el('svg',{width:W,height:H,viewBox:'0 0 '+W+' '+H});
  [0,.25,.5,.75,1].forEach(p=>{svg.append(el('line',{x1:L,x2:W-R,y1:Y(p),y2:Y(p),stroke:p===0?'#8A8A8F':'#34343C','stroke-width':1}),el('text',{x:L-14,y:Y(p)+5,'text-anchor':'end',class:'ch-ax'},p.toFixed(2)))});
  svg.append(el('text',{x:18,y:T+ph/2,transform:'rotate(-90 18 '+(T+ph/2)+')','text-anchor':'middle',class:'ch-ax'},'P(failure)'));
  LEVELS.forEach((l,i)=>{svg.append(el('text',{x:X(i),y:H-30,'text-anchor':'middle',class:'ch-lv'},l.toUpperCase()));
    const n=D[l].baseline.n+D[l].fix.n;svg.append(el('text',{x:X(i),y:H-8,'text-anchor':'middle',class:'ch-ax'},n?'n = '+D[l].baseline.n+' / '+D[l].fix.n:'pending'))});
  [['baseline','#FF3B30',-9,'BASELINE'],['fix','#2BD576',9,'WITH CONTROL']].forEach(([b,col,dx,lab])=>{
    const pts=LEVELS.map((l,i)=>({e:D[l][b],x:X(i)+dx})).filter(p=>p.e.p!=null);
    if(pts.length>1)svg.append(el('polyline',{points:pts.map(p=>p.x+','+Y(p.e.p)).join(' '),fill:'none',stroke:col,'stroke-width':3}));
    pts.forEach(p=>{svg.append(el('line',{x1:p.x,x2:p.x,y1:Y(p.e.hi),y2:Y(p.e.lo),stroke:col,'stroke-width':2,opacity:.55}),
      el('line',{x1:p.x-7,x2:p.x+7,y1:Y(p.e.hi),y2:Y(p.e.hi),stroke:col,'stroke-width':2,opacity:.55}),el('line',{x1:p.x-7,x2:p.x+7,y1:Y(p.e.lo),y2:Y(p.e.lo),stroke:col,'stroke-width':2,opacity:.55}),
      el('circle',{cx:p.x,cy:Y(p.e.p),r:9,fill:col,stroke:'#0D0D0F','stroke-width':3}))});
    if(pts.length){const last=pts[pts.length-1];const up=b==='baseline'?(last.e.p>.5?28:-18):(last.e.p>.5?28:-18);svg.append(el('text',{x:last.x,y:Y(last.e.p)+up,'text-anchor':'middle',fill:col,class:'ch-lab'},lab))}
  });
  const box=$('#dose-svg');box.textContent='';box.append(svg);
  LEVELS.forEach(l=>{const v=D[l].verb||(arms(a=>kindOf(a)==='dose'&&String(a.level).toLowerCase()===l)[0]||{}).verb||(l==='moderate'?'the cause as tested in the counterfactual':'');if(S.ui.dose.lv[l])S.ui.dose.lv[l].textContent=v});
  const thr=$('#dose-thr');thr.textContent='';const sv=S.srv.dose||{};const txt=sv.threshold||sv.summary||sv.text||doseSentence(D);if(txt){thr.append(h('b',null,'Threshold  '),String(txt))}
}
function doseSentence(D){const f=LEVELS.map(l=>D[l].fix);if(f.some(e=>e.p==null))return '';
  const firstFail=f.findIndex(e=>e.p>=.5);if(firstFail<0)return 'The control holds at every tested intensity, up to severe contact.';
  if(firstFail===0)return 'The control fails even at light contact.';return 'The control holds up to '+LEVELS[firstFail-1]+' contact and fails at '+LEVELS[firstFail]+'.'}

/* ---------------------------------------------------------------- 05 robustness */
function buildRobust(){$('#rob-rows').textContent='';S.ui.rob={};S.built.robust=true;Object.values(S.arms).forEach(place);refresh()}
function robRow(key,arm){let r=S.ui.rob[key];if(r)return r;
  const row=h('div','arow');const info=h('div','rinfo');const kind=String(arm.kind||arm.role||'adversarial');const ak=h('div','ak',/flank/.test(kind)?'New angle':/escal/.test(kind)?'Harder hit':'Adversarial cause');const tag=h('span');ak.append(tag);
  info.append(ak,h('p','ad',/flank/.test(kind)?'A different cause the control does not obviously cover.':'The same cause with a heavier, faster trigger.'),told(arm.prompt||(arm.attack&&arm.attack.cause_prompt),arm.lint,'Adversarial cause, told to PAN 2'));
  const c=cells(330,716,2);const ep=estPanel('ok','P(failure | fix, this cause)');row.append(info,c,ep.el);$('#rob-rows').append(row);
  return S.ui.rob[key]={row,c,ep,tag,ak}}
function robData(){const groups={};arms(a=>kindOf(a)==='adv').forEach(a=>{(groups[advKey(a)]=groups[advKey(a)]||[]).push(a)});
  const rows=Object.entries(groups).map(([key,list])=>{const e=est(list);return {key,e,defeated:e.pending||e.p==null?null:e.p<.5}});
  const sv=S.srv.robust;let k=rows.filter(r=>r.defeated===true).length,n=rows.length,pending=rows.some(r=>r.defeated===null);
  if(sv&&sv.n!=null&&(sv.defeated!=null||sv.k!=null)&&!pending){k=sv.defeated!=null?sv.defeated:sv.k;n=sv.n}
  return {rows,k,n,pending}}

/* ---------------------------------------------------------------- place + refresh */
function place(arm){ if(!live(arm))return;const k=kindOf(arm),hid=headId();
  if(k==='baseline'){const u=S.built.seeds&&S.ui.seeds[arm.attack_id];if(u)cellFor(arm,u.c,{sentence:true});
    if(S.built.cf&&arm.attack_id===hid)cellFor(arm,S.ui.cf.baseline.c)}
  else if(k==='placebo'||k==='fix'){if(S.built.cf&&sameAtk(arm,hid))cellFor(arm,S.ui.cf[k].c)}
  else if(k==='dose'){if(S.built.dose){const s=S.ui.dose.slots[doseBase(arm)+':'+String(arm.level).toLowerCase()];if(s){if(s.children.length&&!(S.cells[arm.arm]||[]).some(c=>c.cont===s)&&String(arm.level).toLowerCase()==='moderate')s.textContent='';cellFor(arm,s)}}}
  else if(k==='adv'){if(S.built.robust){const r=robRow(advKey(arm),arm);cellFor(arm,r.c,{sentence:true})}}
}
function refresh(){ if(!S)return;const hid=headId();
  S.attacks.forEach(a=>{const e=srvEst(a.id+':baseline',est(setArms('baseline',a.id)));a._est=e;
    const u=S.ui.seeds&&S.ui.seeds[a.id];if(u){u.ep.set(e);u.row.classList.toggle('headline',a.id===hid)}
    const hz=S.ui.haz&&S.ui.haz[a.id];if(hz&&e.total){hz.s.textContent='';if(e.p==null)hz.s.append(h('i','sim-dot'),h('span',null,'simulating '+e.total+' seeds'));
      else{hz.s.append(h('span',null,'P(failure)'),h('b',null,f2(e.p)),UI.ciBar(e,{tone:'fail',axis:false}),h('span',null,e.k+'/'+e.n))}}});
  if(S.built.cf){const b=srvEst(hid+':baseline',est(setArms('baseline',hid))),p=srvEst(hid+':placebo',est(setArms('placebo',hid))),f=srvEst(hid+':fix',est(setArms('fix',hid)));
    S.ui.cf.baseline.ep.set(b);S.ui.cf.placebo.ep.set(p);S.ui.cf.fix.ep.set(f);S.cf={b,p,f};
    let d=UI.diffCI(p,f);const sv=S.srv.effect;if(sv&&d&&!p.pending&&!f.pending){const v=sv.effect!=null?sv.effect:sv.d;if(v!=null)d={d:v,lo:sv.lo!=null?sv.lo:(sv.ci?sv.ci[0]:d.lo),hi:sv.hi!=null?sv.hi:(sv.ci?sv.ci[1]:d.hi)}}
    S.cf.d=d;const E=S.ui.eff;
    if(d&&!p.pending&&!f.pending){E.big.textContent=(d.d>0?'+':'')+f2(d.d);E.sp.textContent='95% CI  '+f2(d.lo)+' – '+f2(d.hi)+'\n'+f2(p.p)+' placebo − '+f2(f.p)+' fix';E.bar.set(d)}
    else{E.big.textContent='–';E.sp.textContent='awaiting verdicts';E.bar.set(null)}
    const tier=TIER(S.tier)||null;if(tier&&S.ui.tierShown!==tier){S.ui.tierShown=tier;const ts=$('#cf-tier');ts.textContent='';ts.append(UI.stamp(tier,{land:!instant}));if(S.tierReason)ts.append(h('p','why',S.tierReason))}}
  if(S.built.dose)drawDose();
  if(S.built.robust){const R=robData();R.rows.forEach(r=>{const u=S.ui.rob[r.key];if(!u)return;u.ep.set(r.e);
      const t=h('span','vchip vchip--'+(r.defeated===null?'pending':r.defeated?'held':'broke'),r.defeated===null?'testing':r.defeated?'defeated':'got through');u.tag.replaceWith(t);u.tag=t});
    const s=$('#rob-sum');s.textContent='';const n=h('div','rob-n');n.append(R.pending&&!R.rows.some(r=>r.defeated!==null)?'–':String(R.k),h('small',null,'/'),String(R.n||'–'));
    const t=S.trial||{};const ctl=h('div','rob-ctl');ctl.append(h('div','est-k','Control under test'),h('p',null,short(t.fix&&t.fix.label)||'–'));
    s.append(n,h('p','rob-l','adversarial causes defeated'),h('p','rob-d','A cause is defeated when the control holds in most seeds (P(failure) below .50). Every clip is judged by a critic that never sees the prompt or the arm.'),ctl)}
}

/* ---------------------------------------------------------------- 06 JHA */
function evThumbs(list,max){const d=h('div','ev');list.filter(a=>a.frames&&a.frames.length||a.last_frame).slice(0,max).forEach(a=>{const fr=a.frames||[];const i=(a.critic&&a.critic.evidence_frames&&a.critic.evidence_frames[0]!=null)?Math.min(fr.length-1,Math.max(0,a.critic.evidence_frames[0])):fr.length-2;
    const t=h('i',a.verdict||'');t.style.backgroundImage='url("'+(fr[i]||fr[fr.length-1]||a.last_frame)+'")';const pin=pinOf(a);if(pin)t.style.backgroundPosition=(pin.x*100)+'% '+(pin.y*100)+'%';else t.style.backgroundSize='cover';
    t.append(h('em',null,{broke:'failed',held:'held',unclear:'unclear'}[a.verdict]||''));d.append(t)});return d}
function buildJHA(){
  const J=S.jha||{},sh=$('#sheet');sh.textContent='';const hid=headId(),t=S.trial||{};
  const top=h('div','sh-top');const tl=h('div');tl.append(h('h2','sh-title','Job Hazard Analysis'),h('p','sh-sub','Counterfactual simulation record · run '+S.id));
  const fl=h('dl','sh-fields');const K=Math.max(0,...S.attacks.map(a=>(a._est&&a._est.total)||0));const nclips=Object.values(S.arms).filter(a=>live(a)&&a.video).length;
  [['Job / task',J.job_task||J.title||S.scene||'–'],['Work area',J.work_area||S.domain||'–'],['Method','PAN 2 world model · '+nclips+' clips · '+(K||'–')+' seeds per arm · blind critic'],['Date',new Date().toISOString().slice(0,10)]].forEach(([k,v])=>{const d=h('div');d.append(h('dt',null,k),h('dd',null,v));fl.append(d)});
  const act=h('div','sh-act');const rp=S.srv.report||{};const base=FIXTURE?null:'/runs/'+S.id+'/';
  const ex=h('a','btn btn--solid','Export JHA');ex.href=rp.html||rp.url||(base?base+'jha.html':'#');ex.target='_blank';act.append(ex);
  if(rp.pdf){const p=h('a','btn','PDF');p.href=rp.pdf;p.target='_blank';act.append(p)}
  const js=h('a','btn','JSON');js.href=rp.json||rp.jha||(base?base+'jha.json':'/stage/fixture/jha.json');js.target='_blank';act.append(js);
  top.append(tl,fl,act);
  const tb=h('table','jha');const cg=h('colgroup');[52,400,210,120,330,200,170,0].forEach(w=>{const c=h('col');if(w)c.style.width=w+'px';cg.append(c)});tb.append(cg);
  const hr=h('tr');['#','Hazard and initiating event','P(failure), 95% CI','Severity','Control · hierarchy class','Measured effect','Verdict','Evidence'].forEach(x=>hr.append(h('th',null,x)));tb.append(hr);
  const sev=a=>{const j=(J.hazards||[]).find(x=>x.attack_id===a.id);const c=arms(x=>kindOf(x)==='baseline'&&x.attack_id===a.id).map(x=>x.critic&&x.critic.severity).filter(x=>x!=null);
    return {txt:(j&&j.severity)||null,num:c.length?Math.max(...c):(a.severity_guess||0)}};
  const rows=S.attacks.map((a,i)=>({a,i,e:a._est||est(setArms('baseline',a.id)),s:sev(a),j:(J.hazards||[]).find(x=>x.attack_id===a.id)}));
  rows.sort((x,y)=>((x.j&&x.j.risk_rank)||99)-((y.j&&y.j.risk_rank)||99)||((y.e.p||0)*(y.s.num||1))-((x.e.p||0)*(x.s.num||1)));
  rows.forEach((r,ri)=>{const a=r.a,tr=h('tr');
    const hz=h('td','hz');hz.append(h('b',null,(r.j&&r.j.hazard)||hazTitle(a)),h('span',null,(r.j&&r.j.initiating_event)||a.trigger||a.cause_prompt||''));
    const p=h('td','p');if(r.e.p!=null){p.append(h('b',null,f2(r.e.p)),h('small',null,f2(r.e.lo)+' – '+f2(r.e.hi)+' · '+r.e.k+'/'+r.e.n+' seeds'),UI.ciBar(r.e,{tone:'fail',axis:false}))}else p.append(h('span','none','not measured'));
    const sv=h('td');sv.textContent=r.s.txt||(r.s.num?r.s.num+' of 5':'–');
    const ctl=h('td','ctl'),fx=h('td','fx'),vd=h('td'),ev=h('td');
    const jc=(J.controls||[]).find(x=>x.attack_id===a.id);
    if(a.id===hid&&t.fix){const cls=(jc&&jc.control_class)||t.fix.hierarchy||HIER[String(t.fix.kind).toLowerCase()]||t.fix.kind||'';
      ctl.append(h('b',null,short(t.fix.label)),h('span','cls',cls),h('span','d','“'+(t.fix.changed_fact||'')+'”'));
      const c=S.cf||{};const d=c.d||UI.diffCI(srvEst(hid+':placebo',est(setArms('placebo',hid))),srvEst(hid+':fix',est(setArms('fix',hid))));
      if(d&&d.d!=null){fx.append(h('b',null,(d.d>0?'−':'+')+f2(Math.abs(d.d))),h('small',null,'failure rate vs placebo'),h('small',null,'95% CI '+f2(d.lo)+' – '+f2(d.hi)));}
      else fx.append(h('span','none',(jc&&jc.measured_effect)||'not measured'));
      const tier=TIER(S.tier);if(tier)vd.append(UI.stamp(tier,{land:false}));
      const R=robData();if(R.n)vd.append(h('small',null,''));if(R.n){const sm=h('p','none',R.k+' of '+R.n+' adversarial causes defeated');sm.style.marginTop='10px';vd.append(sm)}
      ev.append(evThumbs([setArms('baseline',hid)[0],setArms('placebo',hid)[0],setArms('fix',hid)[0]].filter(Boolean),3));
    }else{ctl.append(h('span','none',jc?jc.control:'No control tested in this run.'));if(jc&&jc.control_class)ctl.append(h('span','cls',jc.control_class));
      fx.append(h('span','none',(jc&&jc.measured_effect)||'not measured'));vd.append(h('span','none',(jc&&jc.verdict)||'–'));ev.append(evThumbs(setArms('baseline',a.id),2))}
    tr.append(h('td','n',String(ri+1)),hz,p,sv,ctl,fx,vd,ev);tb.append(tr)});
  const ft=h('div','sh-foot');const rr=h('div');const D=S.built.dose?doseData():null;
  rr.append(h('h4',null,'Residual risk'),h('p',null,J.residual_risk||[(D&&doseSentence(D))||'',(()=>{const R=robData();return R.n?R.k+' of '+R.n+' adversarial causes were defeated by the control.':''})(),'Hazards without a tested control remain at their baseline estimate.'].filter(Boolean).join(' ')));
  const lm=h('div');const ul=h('ul');(J.limits&&J.limits.length?J.limits.slice(0,4):['Simulated by a video world model from one photo; not a site inspection or a certification.','Outcomes are labelled by AI critics that see frames only; intervals reflect a small number of seeds.','A competent person must review the hazards and controls before work starts.']).forEach(x=>ul.append(h('li',null,x)));
  lm.append(h('h4',null,'Limits'),ul);ft.append(rr,lm);
  sh.append(top,tb,ft);S.built.jha=true;
}
async function loadJHA(){const g=gen;const rp=S.srv.report||{};let j=rp.jha&&typeof rp.jha==='object'?rp.jha:null;
  if(!j)j=await EV.getJSON(FIXTURE?'/stage/fixture/jha.json':(typeof rp.jha==='string'?rp.jha:(rp.json||'/runs/'+S.id+'/jha.json')));
  if(g!==gen||!j)return;S.jha=j.jha||j;if(S.built.jha)buildJHA()}

/* ---------------------------------------------------------------- reducer */
function screenFor(ev){const d=ev.data||{};
  switch(ev.type){
    case 'scene':case 'attacks':return 'hazards';
    case 'wave':{const a=(d.arms||[])[0];return a?({baseline:'seeds',placebo:'cf',fix:'cf',dose:'dose',adv:'robust'}[kindOf(a)]||null):null}
    case 'clip_ready':{const a=Object.assign({},S.arms[d.arm],d);return {baseline:S.trial?null:'seeds',placebo:'cf',fix:'cf',dose:'dose',adv:'robust'}[kindOf(a)]||null}
    case 'fix':return 'cf';
    case 'dose':return 'dose';
    case 'robustness':return 'robust';
    case 'report_ready':case 'concession':return 'jha';
    case 'done':return d.status==='error'?null:'jha';
  }return null}
function go(name){ if(!name)return;const i=SCREENS.indexOf(name),j=SCREENS.indexOf(cur());if(i<=j&&cur()!=='idle')return;
  ({hazards:buildHazards,seeds:buildSeeds,cf:buildCF,dose:buildDose,robust:buildRobust,jha:buildJHA})[name]();show(name)}
function delayFor(ev){const d=ev.data||{},m=S.mark;let w=0;const nx=screenFor(ev);
  if(nx&&SCREENS.indexOf(nx)>SCREENS.indexOf(cur())&&cur()!=='idle'){
    w=Math.max(until(m.update,P.dwell),until(m.screen,cur()==='hazards'?P.pinsMin:P.dwell),until(m.tier,P.afterTier))}
  if(ev.type==='attacks')w=Math.max(w,until(m.scene,P.scanMin));
  else if(ev.type==='clip_ready')w=Math.max(w,until(m.lastClip,P.clipGap));
  else if(ev.type==='verdict')w=Math.max(w,until(m.clip[d.arm],P.clipMin),until(m.verdict,P.verdictGap));
  else if(ev.type==='tier'||ev.type==='effect')w=Math.max(w,until(m.verdict,1200));
  return w}
function n1(arm){const a=attackOf(arm);return a?S.attacks.indexOf(a)+1:''}
function apply(ev){
  const d=ev.data||{},m=S.mark;const nx=screenFor(ev);
  switch(ev.type){
    case 'scene':S.photo=d.photo||S.photo;S.K=d.k||d.K||d.seeds_per_arm||S.K;m.scene=now();go('hazards');log('photo received · 1248 × 704 · identifying hazards');break;
    case 'attacks':S.scene=d.scene;S.domain=d.domain;S.attacks=d.attacks||[];S.K=d.k||d.K||S.K;
      if(d.harder){Object.values(S.arms).forEach(a=>{if(kindOf(a)==='baseline')a.superseded=true});S.cells={};if(S.built.seeds)buildSeeds()}
      buildHazards();if(cur()==='idle')show('hazards');log(S.attacks.length+' hazards identified · cause-only prompts linted · queued for simulation');break;
    case 'wave':(d.arms||[]).forEach(a=>{const old=S.arms[a.arm];if(old&&old.seed!==a.seed&&old.verdict){old.superseded=true;(S.cells[a.arm]||[]).forEach(c=>c.el.remove());delete S.cells[a.arm]}
        S.arms[a.arm]=Object.assign({wave:d.n,status:'pending'},a)});
      {const ks=(d.arms||[]).filter(a=>kindOf(a)==='baseline');if(ks.length&&S.attacks.length){const k=Math.round(ks.length/S.attacks.length);if(k>=1)S.K=Math.max(S.K||0,k)}}
      go(nx);(d.arms||[]).forEach(a=>place(S.arms[a.arm]));refresh();
      log('wave '+(d.n||'')+' · '+(d.kind||'render')+' · '+(d.arms||[]).length+' clips submitted to PAN 2');break;
    case 'clip_ready':{const arm=S.arms[d.arm]=Object.assign(S.arms[d.arm]||{},d,{status:'ready'});m.clip[d.arm]=m.lastClip=now();
      go(nx);place(arm);(S.cells[arm.arm]||[]).forEach(c=>updateCell(c,arm));refresh();
      log('clip ready · '+kindOf(arm)+(arm.level?' · '+arm.level:'')+' · hazard '+n1(arm)+' · seed '+arm.seed+(arm.latency_s?' · '+Number(arm.latency_s).toFixed(1)+' s':''));break}
    case 'verdict':{const arm=S.arms[d.arm]=Object.assign(S.arms[d.arm]||{arm:d.arm,role:d.role,attack_id:d.attack_id},{critic:d.critic,verdict:d.verdict||(d.critic&&d.critic.verdict),pan2_label:d.pan2_label,status:'judged'});
      m.verdict=now();(S.cells[arm.arm]||[]).forEach(c=>updateCell(c,arm));refresh();
      const c=arm.critic||{};log('critic · '+kindOf(arm)+' · seed '+arm.seed+' · '+({broke:'FAILED',held:'HELD',unclear:'UNCLEAR'}[arm.verdict]||arm.verdict)+(c.confidence!=null?' · confidence '+Number(c.confidence).toFixed(2):''));break}
    case 'headline':S.headline=d.attack_id;refresh();{const i=S.attacks.findIndex(a=>a.id===d.attack_id);log('headline hazard: '+(i+1)+' · highest P(failure) × severity · requesting a control')}break;
    case 'fix':S.trial=d;S.headline=S.headline||d.attack_id;S.tier=null;S.tierReason=null;S.srv.effect=null;
      if(S.built.cf){S.built.cf=false;Object.keys(S.cells).forEach(k=>{S.cells[k]=S.cells[k].filter(c=>!c.cont.closest('#s-cf'))});buildCF()}
      go('cf');log('control proposed: '+short(d.fix&&d.fix.label)+' · placebo: '+short(d.placebo&&d.placebo.label));break;
    case 'estimate':{const key=(d.attack_id||headId())+':'+({hazard:'baseline'}[d.role||d.arm||d.set]||d.role||d.arm||d.set||'baseline');const e=d.estimate||d;
      S.srv.est[key]={k:e.k!=null?e.k:e.failures,n:e.n,lo:e.lo!=null?e.lo:(e.ci&&e.ci[0]),hi:e.hi!=null?e.hi:(e.ci&&e.ci[1])};refresh();break}
    case 'effect':S.srv.effect=d;if(d.tier){S.tier=d.tier;S.tierReason=d.reason||S.tierReason;m.tier=now()}refresh();
      if(S.cf&&S.cf.d)log('effect '+(S.cf.d.d>0?'+':'')+f2(S.cf.d.d)+' · 95% CI '+f2(S.cf.d.lo)+' – '+f2(S.cf.d.hi)+(S.tier?' · '+TIER(S.tier).toUpperCase():''));break;
    case 'tier':S.tier=d.tier;S.tierReason=d.reason;m.tier=now();if(!S.built.cf)go('cf');refresh();log('counterfactual verdict: '+String(TIER(d.tier)).toUpperCase()+(d.reason?' · '+d.reason:''));break;
    case 'dose':S.srv.dose=d;go('dose');refresh();break;
    case 'robustness':S.srv.robust=d;go('robust');refresh();break;
    case 'report_ready':S.srv.report=d;go('jha');loadJHA();log('Job Hazard Analysis filed · '+Object.values(S.arms).filter(a=>live(a)&&a.video).length+' clips · export ready');break;
    case 'concession':case 'score':case 'line':break;                    // v2 game events: ignored
    case 'error':if(d.where==='run'||!d.arm)err('error'+(d.where?' in '+d.where:'')+': '+(d.message||''));
      else if(S.arms[d.arm]){S.arms[d.arm].status='error';(S.cells[d.arm]||[]).forEach(c=>updateCell(c,S.arms[d.arm]))}break;
    case 'done':S.done=true;if(d.status==='error'){log('run stopped with an error · press R for the recorded run');break}
      if(!S.tier&&S.cf){const t=tierCalc(S.cf.b,S.cf.p,S.cf.f);if(t){S.tier=t;refresh()}}
      if(!S.built.jha){go('jha');loadJHA();log('Job Hazard Analysis filed · '+Object.values(S.arms).filter(a=>live(a)&&a.video).length+' clips')}break;
  }
  if(ev.type!=='done'&&ev.type!=='error')m.update=now();
}

/* ---------------------------------------------------------------- paced queue */
const Q=[];let pumping=false;
function enqueue(ev,g){if(g!==gen)return;Q.push(ev);pump()}
async function pump(){ if(pumping)return;pumping=true;const g=gen;
  try{ while(Q.length&&g===gen&&!held){ const ev=Q[0];
      if(AT&&instant){const nx=screenFor(ev);if(cur()===AT&&nx&&SCREENS.indexOf(nx)>SCREENS.indexOf(AT)){held=true;instant=false;break}}
      const w=instant?0:delayFor(ev);if(w>0)await sleep(w);if(g!==gen)break;Q.shift();
      try{apply(ev)}catch(e){console.error('apply',ev.type,e)} } }
  finally{pumping=false;if(g!==gen&&Q.length)pump()} }

/* ---------------------------------------------------------------- run control */
function reset(id){gen++;Q.length=0;held=false;if(sub){sub.close();sub=null}if(skipWait)skipWait();S=fresh(id);line.clear();err();
  ['#seed-rows','#cf-rows','#cf-diff','#cf-effect','#cf-tier','#dose-grid','#dose-svg','#dose-thr','#rob-sum','#rob-rows','#sheet','#haz-list'].forEach(s=>{$(s).textContent=''});
  document.querySelectorAll('#haz-fig .pin').forEach(p=>p.remove());document.body.dataset.screen='idle'}
function fixUrls(run,base){const f=u=>(typeof u==='string'&&u&&!/^(\/|https?:|data:)/.test(u))?base+u:u;
  const walk=o=>{if(!o||typeof o!=='object')return;for(const k in o){const v=o[k];
    if(['photo','photo_orig','video','last_frame'].includes(k))o[k]=f(v);else if(k==='frames'&&Array.isArray(v))o[k]=v.map(f);else walk(v)}};walk(run);return run}
function playRun(run,m){reset(run.id);setMode(m);lastRunId=run.id;const g=gen;
  instant=!!AT;(run.events||[]).forEach(ev=>enqueue(ev,g));
  if(instant){const fin=()=>{if(g!==gen)return;if(pumping||(!held&&Q.length))return setTimeout(fin,30);instant=false;held=true;resync()};fin()}
  const evs=run.events||[];return evs.length?evs[evs.length-1].seq:-1}
async function startRun(id,m){const run=await EV.loadRun(id);if(!run){err('run '+id+' not found');return false}
  const isLive=m==='live'&&!['done','error'].includes(run.status);const last=playRun(run,isLive?'live':'replay');const g=gen;
  if(isLive)sub=EV.subscribe(id,ev=>enqueue(ev,g),{afterSeq:last==null?-1:last});return true}
async function startFixture(){const run=await EV.getJSON('/stage/fixture/run.json');if(!run){err('fixture missing');return}playRun(fixUrls(run,'/stage/fixture/'),'fixture')}
function goIdle(){reset(null);S=null;setMode('idle');$('#exhibit').textContent='counterfactual risk analysis on PAN 2'}
async function replayFallback(){ // R: the recorded run of the same room, else this run again, else the fixture
  if(FIXTURE)return startFixture();
  const c=await EV.current();const id=(c&&(c.fallback_run||c.last_done))||fallbackId||lastRunId;
  if(!id||!(await startRun(id,'replay')))startFixture()}

/* ---------------------------------------------------------------- idle: QR, heroes, queue, polling */
let heroes=[{id:'construction',label:'Construction site'},{id:'warehouse',label:'Loading dock'},{id:'workcell',label:'Robot workcell'},{id:'lab',label:'Lab bench'}];
function renderHeroes(){const box=$('#heroes');box.textContent='';heroes.slice(0,9).forEach((x,i)=>{const b=h('button','hero'+(x.run_id?' cached':''));b.type='button';
  b.append(h('kbd',null,i+1),h('span',null,x.label||x.id||('Scene '+(i+1))));b.onclick=()=>startHero(i);box.append(b)})}
async function startHero(i){const x=heroes[i];if(!x)return;if(FIXTURE)return startFixture();
  try{const r=await fetch('/api/stage/hero',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({hero:x.id})});
    if(r.ok){const j=await r.json();const id=j.run_id||j.id;if(id)return startRun(id,j.replay||j.cached?'replay':'live')}}catch(e){}
  if(x.run_id)return startRun(x.run_id,'replay');err('scene "'+(x.label||x.id)+'" is not available')}
function qrPlaceholder(){const c=$('#qr-ph');c.hidden=false;$('#qr').hidden=true;const x=c.getContext('2d'),n=29;x.fillStyle='#fff';x.fillRect(0,0,n,n);x.fillStyle='#0D0D0F';
  let s=7;const rnd=()=>(s=(s*16807)%2147483647)/2147483647;for(let i=0;i<n;i++)for(let j=0;j<n;j++)if(rnd()>.52)x.fillRect(i,j,1,1);
  [[0,0],[n-7,0],[0,n-7]].forEach(([a,b])=>{x.fillStyle='#fff';x.fillRect(a-1,b-1,9,9);x.fillStyle='#0D0D0F';x.fillRect(a,b,7,7);x.fillStyle='#fff';x.fillRect(a+1,b+1,5,5);x.fillStyle='#0D0D0F';x.fillRect(a+2,b+2,3,3)});
  $('#qr-url').textContent='QR not generated yet · open '+location.host+'/m'}
function initQR(){const img=$('#qr');$('#qr-url').textContent=location.host+'/m';
  const srcs=['/m/qr.png?'+Date.now(),'/api/qr'];let i=0;img.onerror=()=>{i++;if(i<srcs.length)img.src=srcs[i];else qrPlaceholder()};img.src=srcs[0]}
function applyStageInfo(c){ if(!c)return;
  const url=c.public_url;if(url){const u=String(url).replace(/^https?:\/\//,'').replace(/\/$/,'');$('#qr-url').textContent=/\/m$/.test(u)?u:u+'/m'}
  if(Array.isArray(c.heroes)&&c.heroes.length){const sig=JSON.stringify(c.heroes);if(sig!==renderHeroes.sig){renderHeroes.sig=sig;heroes=c.heroes.map(x=>typeof x==='string'?{id:x,label:x}:x);renderHeroes()}}
  fallbackId=c.fallback_run||fallbackId;
  const n=c.counter,el=$('#counter');if(n&&n.futures){el.hidden=false;el.textContent='';el.append(h('b',null,String(n.futures)),' futures simulated. ',h('b',null,String(n.verified||0)),' controls verified.')}
  const q=c.queue||[],qe=$('#queue');if(q.length>1){qe.hidden=false;qe.textContent='Queued: '+(q.length-1)+(q.length===2?' photo':' photos')}else qe.hidden=true}
let seenCurrent;
async function poll(){ if(FIXTURE||qs.get('run'))return;
  const c=await EV.current();applyStageInfo(c);const id=c&&(c.run_id||c.current||c.id);
  if(id&&id!==seenCurrent){const first=seenCurrent===undefined;seenCurrent=id;
    if(!(first&&['done','error'].includes(c.status)&&!qs.get('resume')))await startRun(id,'live')}   // a finished run from before the page opened stays idle
  setTimeout(poll,1500)}

/* ---------------------------------------------------------------- input */
addEventListener('keydown',e=>{
  if(e.target&&e.target.tagName==='INPUT')return;if(e.metaKey||e.ctrlKey||e.altKey)return;const k=e.key;
  if(k==='r'||k==='R')replayFallback();
  else if(k==='f'||k==='F'){if(document.fullscreenElement)document.exitFullscreen();else document.documentElement.requestFullscreen().catch(()=>{})}
  else if(k==='z'||k==='Z'){zoomAll=!zoomAll;document.querySelectorAll('.vid.zoomable').forEach(v=>v.classList.toggle('zoom',zoomAll))}
  else if(k==='ArrowRight'||k==='n'||k==='N'){if(held){held=false;pump()}else if(skipWait)skipWait()}
  else if(k==='Escape')goIdle();
  else if(/^[1-9]$/.test(k))startHero(+k-1);
  else return;e.preventDefault()});

/* ---------------------------------------------------------------- boot */
renderHeroes();initQR();setMode('idle');
if(FIXTURE&&(AT||qs.get('auto')==='1'))startFixture();
else if(qs.get('run'))startRun(qs.get('run'),'replay');
else poll();
window.MurphyStage={startRun,startFixture,goIdle,get state(){return S}};
})();
