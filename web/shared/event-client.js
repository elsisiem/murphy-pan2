/* MURPHY event client — web/shared/event-client.js (L3). Reusable by /m, /wall, /report.
   window.MurphyEvents
     .getJSON(url)                         → Promise<json|null>   (never throws)
     .loadRun(id)                          → Promise<run.json|null>   GET /api/runs/{id}
     .current()                            → Promise<stage state|null> GET /api/stage/current
     .subscribe(id, onEvent, {afterSeq, query})   → {close()}  SSE /api/runs/{id}/events  (query '?replay=1&speed=2' = server-side replay)
          onEvent({seq, t, type, data})  — named SSE events and plain `data:` messages both work;
          events with seq <= afterSeq (already replayed from run.json) are dropped.
     .replay(run, onEvent, {speed})        → {stop()}  re-emit run.events on their recorded clock
   Event types: scene, attacks, wave, clip_ready, verdict, headline, fix, estimate, effect, tier, dose, robustness, report_ready, error, done */
(function(){
  const TYPES=["scene","attacks","wave","clip_ready","verdict","headline","fix","estimate","effect","tier","dose","robustness","report_ready","line","score","concession","error","done","queue"];
  async function getJSON(url,opts){try{const r=await fetch(url,Object.assign({cache:'no-store'},opts));if(!r.ok)return null;return await r.json()}catch(e){return null}}
  const loadRun=id=>getJSON('/api/runs/'+encodeURIComponent(id));
  const current=()=>getJSON('/api/stage/current');
  function norm(type,raw){
    let d=raw;try{if(typeof raw==='string')d=JSON.parse(raw)}catch(e){d={text:raw}}
    if(d&&typeof d==='object'&&d.type&&('data' in d))return {seq:d.seq,t:d.t,type:d.type,data:d.data||{}};
    if(d&&typeof d==='object'&&d.event&&('data' in d))return {seq:d.seq,t:d.t,type:d.event,data:d.data||{}};
    return {type:type||(d&&d.type)||'message',data:d||{}};
  }
  function subscribe(id,onEvent,opts={}){
    let last=opts.afterSeq==null?-1:opts.afterSeq,closed=false;
    const es=new EventSource('/api/runs/'+encodeURIComponent(id)+'/events'+(opts.query||''));
    const take=(type,e)=>{if(closed)return;const ev=norm(type,e.data);
      if(ev.seq!=null){if(ev.seq<=last)return;last=ev.seq}
      onEvent(ev)};
    TYPES.forEach(t=>es.addEventListener(t,e=>take(t,e)));
    es.onmessage=e=>take(null,e);
    es.onerror=()=>{if(opts.onError)opts.onError(es)};
    return {close(){closed=true;es.close()},es};
  }
  function replay(run,onEvent,opts={}){
    const evs=(run&&run.events)||[];const speed=opts.speed||1;let stopped=false;const timers=[];
    const t0=evs.length?evs[0].t||0:0;
    evs.forEach(ev=>timers.push(setTimeout(()=>{if(!stopped)onEvent(ev)},Math.max(0,((ev.t||0)-t0)*1000/speed))));
    return {stop(){stopped=true;timers.forEach(clearTimeout)}};
  }
  window.MurphyEvents={TYPES,getJSON,loadRun,current,subscribe,replay};
})();
