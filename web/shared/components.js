/* MURPHY shared UI helpers — web/shared/components.js (L3). No build step.
   <script src="/shared/components.js"></script>  →  window.MurphyUI
     MurphyUI.stamp('verified')             → <span class="stamp stamp--verified land">VERIFIED</span>  (verified | inconclusive | refuted)
     MurphyUI.pin(1, {x:.58,y:.34})         → absolutely-positioned numbered pin (parent must be position:relative)
     MurphyUI.wilson(k, n)                  → {k,n,p,lo,hi}  Wilson 95% interval;  MurphyUI.diffCI(a, b) → {d,lo,hi} (Newcombe)
     MurphyUI.ciBar(est, {tone, signed})    → 0..1 track with interval band + point; el.set(est) to update
     MurphyUI.vchip('broke'|'held'|'unclear') → small per-clip verdict chip
     MurphyUI.typer(el, {cps})              → {say(text) → Promise, clear()}
     MurphyUI.diff(prompt, from, to, kind)  → <p class="diff"> with del/ins around the one changed clause
*/
(function(){
  const h=(tag,cls,txt)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e};

  function injectInk(){
    if(document.getElementById('m-ink'))return;
    const d=document.createElement('div');
    d.innerHTML='<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="m-ink" x="-6%" y="-10%" width="112%" height="120%">'
      +'<feTurbulence type="fractalNoise" baseFrequency=".04 .06" numOctaves="2" seed="7" result="w"/>'
      +'<feDisplacementMap in="SourceGraphic" in2="w" scale="3.2" xChannelSelector="R" yChannelSelector="G" result="d"/>'
      +'<feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="1" seed="3" result="g"/>'
      +'<feColorMatrix in="g" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -3.4 2.75" result="m"/>'
      +'<feComposite in="d" in2="m" operator="in"/></filter></svg>';
    document.body.appendChild(d.firstChild);
  }

  const STAMP_TEXT={verified:'VERIFIED',inconclusive:'INCONCLUSIVE',refuted:'REFUTED',broken:'REFUTED'};
  function stamp(kind,opts={}){
    injectInk();
    const k=String(kind||'unclear').toLowerCase();
    const e=h('span','stamp stamp--'+k+(opts.land===false?'':' land'),opts.text||STAMP_TEXT[k]||k.toUpperCase());
    if(opts.rot!=null)e.style.setProperty('--rot',opts.rot+'deg');
    if(opts.size)e.style.fontSize=opts.size+'px';
    return e;
  }

  function pin(n,pos,opts={}){
    const e=h('div','pin'+(opts.small?' pin--sm':'')+(opts.drop===false?'':' drop'));
    e.append(h('i'),h('b',null,String(n)));
    if(pos){e.style.left=(pos.x*100)+'%';e.style.top=(pos.y*100)+'%'}
    if(opts.delay)e.style.animationDelay=opts.delay+'ms';
    return e;
  }

  /* ---- statistics: Wilson score interval, Newcombe interval for a difference of proportions */
  function wilson(k,n,z){z=z||1.96;if(!n)return {k:0,n:0,p:null,lo:0,hi:1};
    const p=k/n,d=1+z*z/n,c=(p+z*z/(2*n))/d,w=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;
    return {k,n,p,lo:Math.max(0,c-w),hi:Math.min(1,c+w)}}
  function diffCI(a,b){ // a.p - b.p
    if(!a||!b||a.p==null||b.p==null)return null;const d=a.p-b.p;
    return {d,lo:Math.max(-1,d-Math.sqrt(Math.pow(a.p-a.lo,2)+Math.pow(b.hi-b.p,2))),hi:Math.min(1,d+Math.sqrt(Math.pow(a.hi-a.p,2)+Math.pow(b.p-b.lo,2)))}}
  const f2=x=>x==null||isNaN(x)?'–':(Math.round(x*100)/100).toFixed(2).replace(/^(-?)0\./,'$1.');
  /* 0..1 track (or -1..1 with opts.signed) with the interval band, caps and point estimate */
  function ciBar(est,opts={}){
    const e=h('div','ci'+(opts.tone?' ci--'+opts.tone:''));const lo0=opts.signed?-1:0,span=opts.signed?2:1;
    const X=v=>((v-lo0)/span*100)+'%';
    e.append(h('i','trk'));(opts.signed?[-1,-.5,0,.5,1]:[0,.25,.5,.75,1]).forEach(v=>{const t=h('i','tk'+(v===0&&opts.signed?' z':''));t.style.left=X(v);e.append(t)});
    const band=h('i','band'),c1=h('i','cap'),c2=h('i','cap'),pt=h('i','pt');e.append(band,c1,c2,pt);
    if(opts.axis!==false)(opts.signed?[-1,0,1]:[0,.5,1]).forEach((v,i)=>{const a=h('span','ax'+(i===2?' r':''),opts.signed&&v>0?'+1':String(v));a.style.left=X(v);e.append(a)});
    function set(s){const p=s&&(s.p!=null?s.p:s.d);if(!s||p==null){e.classList.add('empty');return}
      e.classList.remove('empty');band.style.left=X(s.lo);band.style.width=((s.hi-s.lo)/span*100)+'%';c1.style.left=X(s.lo);c2.style.left='calc('+X(s.hi)+' - 2px)';pt.style.left=X(p)}
    set(est);e.set=set;return e;
  }
  function vchip(v){const k=String(v||'pending').toLowerCase();return h('span','vchip vchip--'+k,{broke:'Failed',held:'Held',unclear:'Unclear',pending:'Rendering'}[k]||k)}

  function typer(el,opts={}){
    const cps=opts.cps||34;let token=0;
    const text=h('span','typed');const cur=h('span','cursor');el.textContent='';el.append(text,cur);
    return {el,
      say(str,o={}){const my=++token;str=String(str||'');
        if(o.append){text.textContent+=(text.textContent?'\n':'')}else text.textContent='';
        const base=text.textContent;let i=0;
        return new Promise(res=>{(function tick(){if(my!==token)return res(false);
          i++;text.textContent=base+str.slice(0,i);
          if(i>=str.length)return res(true);
          const ch=str[i-1];setTimeout(tick,(/[.,?!]/.test(ch)?5.5:1)*1000/cps)})()})},
      set(str){token++;text.textContent=str||''},clear(){token++;text.textContent=''}};
  }

  /* One-clause diff: show `prompt` (the original cause) with `from` struck and `to` inserted. */
  function diff(prompt,from,to,kind){
    const p=h('p','diff');prompt=String(prompt||'');
    const i=from?prompt.indexOf(from):-1;
    if(i<0){if(from){p.append(h('del',null,from),' ')}p.append(Object.assign(h('ins',kind==='placebo'?'placebo':''),{textContent:to||''}));return p}
    p.append(prompt.slice(0,i),h('del',null,from),' ',h('ins',kind==='placebo'?'placebo':'',to||''),prompt.slice(i+from.length));
    return p;
  }

  window.MurphyUI={h,injectInk,stamp,pin,typer,diff,wilson,diffCI,ciBar,vchip,f2,STAMP_TEXT};
})();
