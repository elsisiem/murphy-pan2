/* MURPHY shared UI helpers — web/shared/components.js (L3). No build step.
   <script src="/shared/components.js"></script>  →  window.MurphyUI
     MurphyUI.stamp('broke')                → <span class="stamp stamp--broke land">BROKE</span>
     MurphyUI.pin(1, {x:.58,y:.34})         → absolutely-positioned numbered pin (parent must be position:relative)
     MurphyUI.scoreboard(el)                → {set({murphy, you})} flip counter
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

  const STAMP_TEXT={broke:'BROKE',held:'HELD',unclear:'UNCLEAR',verified:'VERIFIED',inconclusive:'INCONCLUSIVE',broken:'BROKEN',pending:'PENDING'};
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

  function flipCell(){
    const c=h('span','flip');let v=null;
    const cur=h('span','new','0');c.append(cur);
    return {el:c,set(n){n=String(n);if(n===v)return;const first=v===null;const prev=v;v=n;
      c.querySelectorAll('.old').forEach(o=>o.remove());
      if(first){cur.textContent=n;return}
      const old=h('span','old',prev);cur.textContent=n;c.append(old);
      c.classList.remove('go');void c.offsetWidth;c.classList.add('go');
      old.addEventListener('animationend',()=>old.remove(),{once:true});}};
  }
  function scoreboard(el,opts={}){
    el.classList.add('score');if(opts.xl)el.classList.add('score--xl');el.textContent='';
    const m=flipCell(),y=flipCell();
    const a=h('span','side');a.append(h('span','who who--murphy','MURPHY'),m.el);
    const b=h('span','side');b.append(y.el,h('span','who who--you',opts.youLabel||'YOU'));
    el.append(a,h('span','dot'),b);
    return {set(s){m.set(s&&s.murphy!=null?s.murphy:0);y.set(s&&s.you!=null?s.you:0)}};
  }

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

  window.MurphyUI={h,injectInk,stamp,pin,scoreboard,typer,diff,STAMP_TEXT};
})();
