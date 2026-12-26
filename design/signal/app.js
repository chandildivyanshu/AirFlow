const diagram = document.querySelector('#diagram');
const svgNS = 'http://www.w3.org/2000/svg';
const project = (x, y, z = 0) => [98 + 440 * x + 210 * y, 205 - 137 * x + 122 * y + z];
const pt = p => p.map(n => n.toFixed(1)).join(',');
const line = (a, b, attrs) => `<path d="M${pt(a)}L${pt(b)}" ${attrs}/>`;
function rounded(x, y, w, h, z, r = .035) {
  const p = (a, b) => pt(project(a, b, z));
  return `M${p(x+r,y)}L${p(x+w-r,y)}Q${p(x+w,y)} ${p(x+w,y+r)}L${p(x+w,y+h-r)}Q${p(x+w,y+h)} ${p(x+w-r,y+h)}L${p(x+r,y+h)}Q${p(x,y+h)} ${p(x,y+h-r)}L${p(x,y+r)}Q${p(x,y)} ${p(x+r,y)}Z`;
}
function layer(z, index) {
  const a=project(.035,1,z), b=project(.965,1,z), c=project(1,.965,z), d=project(1,.035,z);
  const al=[a[0],a[1]+11], bl=[b[0],b[1]+11], cl=[c[0],c[1]+11], dl=[d[0],d[1]+11];
  let out=`<g class="glass-layer" data-layer="${index}">`;
  out+=`<path d="M${pt(a)}L${pt(b)}L${pt(c)}L${pt(d)}L${pt(dl)}L${pt(cl)}L${pt(bl)}L${pt(al)}Z" fill="url(#edge)" stroke="#8a8ea6" stroke-opacity=".65" stroke-width="1.1"/>`;
  out+=`<path d="${rounded(0,0,1,1,z)}" fill="url(#glass${index})" stroke="${index===0?'#536ed0':'#6278cf'}" stroke-opacity="${index===0?'.95':'.68'}" stroke-width="${index===0?'1.9':'1.3'}"/>`;
  out+=`<path d="${rounded(.012,.016,.976,.968,z-1,.03)}" fill="none" stroke="#e8f0ff" stroke-opacity=".22" stroke-width=".8"/>`;
  for(let i=1;i<28;i++) {
    const f=i/28, opacity=i%4===0?.28:.13;
    out+=line(project(.025,f,z-.8),project(.975,f,z-.8),`stroke="#5873d0" stroke-opacity="${opacity}" stroke-width=".65"`);
    out+=line(project(f,.025,z-.8),project(f,.975,z-.8),`stroke="#5873d0" stroke-opacity="${opacity}" stroke-width=".65"`);
  }
  out+=`<path d="${rounded(.006,.006,.988,.988,z-1.5)}" fill="url(#reflection)" opacity="${index===0?'.8':'.44'}"/>`;
  out+=line(project(.04,1,z),project(.96,1,z),`stroke="#eaf3ff" stroke-opacity="${index===0?'.85':'.53'}" stroke-width="1.8"`);
  if(index===0) {
    const route=[project(.08,.5,z-3),project(.91,.5,z-3)];
    out+=`<path d="M${pt(route[0])}L${pt(route[1])}" stroke="#6385ed" stroke-width="9" opacity=".37" filter="url(#glow)" fill="none"/>`;
    out+=line(...route,'stroke="#4b63cc" stroke-width="2.5" fill="none"');
    for(const x of [.13,.41,.69]) {
      const a=project(x,.64,z-4),b=project(x+.18,.64,z-4),c=project(x+.18,.36,z-4);
      out+=`<path d="M${pt(a)}L${pt(b)}L${pt(c)}L${pt([c[0],c[1]-11])}L${pt([b[0],b[1]-11])}L${pt([a[0],a[1]-11])}Z" fill="#647cda" fill-opacity=".9" stroke="#5269c9" stroke-width=".9"/>`;
      out+=`<path d="${rounded(x,.36,.18,.28,z-15,.028)}" fill="url(#nodefill)" stroke="#4b63cc" stroke-width="1.6"/>`;
      out+=`<path d="${rounded(x+.014,.39,.152,.22,z-16,.022)}" fill="none" stroke="#f3f7ff" stroke-opacity=".7" stroke-width=".9"/>`;
      const p=project(x+.09,.50,z-18);
      out+=`<circle cx="${p[0]}" cy="${p[1]}" r="3" fill="#ffffff" filter="url(#smallglow)"/>`;
    }
    for(const [x,y] of [[.06,.12],[.94,.12],[.06,.88],[.94,.88]]) {
      const p=project(x,y,z-3); out+=`<circle cx="${p[0]}" cy="${p[1]}" r="3.4" fill="#405bce"/><circle cx="${p[0]}" cy="${p[1]}" r="6.5" fill="none" stroke="#536dce" stroke-opacity=".65"/>`;
    }
  } else {
    for(let j=0;j<4;j++) {
      const y=.19+j*.20, start=project(.08,y,z-3), mid=project(.44,y,z-3), turn=project(.56,y+.07,z-3), end=project(.91,y+.07,z-3);
      out+=`<path d="M${pt(start)}L${pt(mid)}L${pt(turn)}L${pt(end)}" fill="none" stroke="#4864cc" stroke-width="${j===1?2:1}" stroke-opacity="${j===1?.8:.48}"/>`;
      for(const p of [start,end]) out+=`<circle cx="${p[0]}" cy="${p[1]}" r="2.8" fill="#4965ce" opacity=".9"/>`;
    }
  }
  return out+'</g>';
}
diagram.innerHTML=`<defs>
  <linearGradient id="edge" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#9db4ff" stop-opacity=".8"/><stop offset=".45" stop-color="#657de1" stop-opacity=".82"/><stop offset="1" stop-color="#5369ca" stop-opacity=".9"/></linearGradient>
  <linearGradient id="glass0" x1="0" x2=".9" y1="0" y2="1"><stop stop-color="#e4eeff" stop-opacity=".85"/><stop offset=".4" stop-color="#a7b8fa" stop-opacity=".7"/><stop offset="1" stop-color="#7892ed" stop-opacity=".66"/></linearGradient>
  <linearGradient id="glass1" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#c8dbff" stop-opacity=".8"/><stop offset=".55" stop-color="#9bacf2" stop-opacity=".7"/><stop offset="1" stop-color="#7890e3" stop-opacity=".72"/></linearGradient>
  <linearGradient id="glass2" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#c9d9ff" stop-opacity=".8"/><stop offset=".5" stop-color="#a2b3f3" stop-opacity=".74"/><stop offset="1" stop-color="#8296e4" stop-opacity=".76"/></linearGradient>
  <linearGradient id="glass3" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#c4d5ff" stop-opacity=".85"/><stop offset=".6" stop-color="#a0b2f6" stop-opacity=".75"/><stop offset="1" stop-color="#788de0" stop-opacity=".78"/></linearGradient>
  <linearGradient id="nodefill" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#edf5ff" stop-opacity=".95"/><stop offset="1" stop-color="#8299f0" stop-opacity=".85"/></linearGradient>
  <linearGradient id="reflection" x1="0" x2="1" y1=".15" y2=".8"><stop stop-color="#d1d4e1" stop-opacity=".18"/><stop offset=".27" stop-color="#cacedf" stop-opacity=".02"/><stop offset=".39" stop-color="#d8dae3" stop-opacity=".16"/><stop offset=".47" stop-color="#c2c6dd" stop-opacity=".015"/><stop offset=".75" stop-color="#c2c6dd" stop-opacity=".01"/><stop offset="1" stop-color="#405bce" stop-opacity=".1"/></linearGradient>
  <filter id="glow" x="-50%" y="-100%" width="200%" height="300%"><feGaussianBlur stdDeviation="5"/></filter>
  <filter id="smallglow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="2.2" result="blur"/><feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  <radialGradient id="halo"><stop stop-color="#9097bd" stop-opacity=".16"/><stop offset="1" stop-color="#9097bd" stop-opacity="0"/></radialGradient>
</defs>
<ellipse cx="462" cy="340" rx="398" ry="305" fill="url(#halo)"/>
<g opacity=".4" stroke="#888a96" fill="none" stroke-width=".8" stroke-dasharray="3 6">
  ${[[.035,.035],[.965,.035],[.035,.965],[.965,.965]].map(([x,y])=>line(project(x,y,-9),project(x,y,291),'')).join('')}
</g>
${[3,2,1,0].map(i=>layer(i*85,i)).join('')}
<circle id="flow-pulse" r="4.2" fill="#ffffff" filter="url(#smallglow)"/>
<g fill="#4d6098" font-family="Consolas,monospace" font-size="10" letter-spacing="1.1" opacity=".85">
  <path d="M748 188h22l17-17h49" stroke="#647ac3" stroke-width="1" fill="none"/><circle cx="748" cy="188" r="2.5" fill="#4c63c7"/><text x="790" y="163">FLOW</text>
  <path d="M750 445h18l15 15h52" stroke="#647ac3" stroke-width="1" fill="none"/><circle cx="750" cy="445" r="2.5" fill="#4c63c7"/><text x="785" y="476">RUNTIME</text>
</g>
<g fill="#52669a" opacity=".7" font-family="Consolas,monospace" font-size="9" letter-spacing="1"><text x="81" y="590">FIG. 01</text><path d="M81 600h43m-43 0v-7m43 7v-7" stroke="#667abe" fill="none"/></g>`;

const content = document.querySelector('#workspace-content');
const dialog = document.querySelector('#auth-dialog');
let currentView='home', selectedNode=0, approved=false;
const nodes=[['Research','Collect sources and synthesize findings.'],['Write','Draft the weekly research brief from the findings.'],['Approval','Review the draft before publishing the brief.']];
const status = () => `<span class="status${approved?' done':''}">${approved?'Approved':'Awaiting approval'}</span>`;
const header = (label,title,description,button='') => `<div class="content-top"><div><div class="section-label">${label}</div><h3>${title}</h3><p>${description}</p></div>${button}</div>`;
function render() {
  document.querySelectorAll('.workspace-nav [data-view]').forEach(el=>{
    el.classList.toggle('selected',el.dataset.view===currentView);
    if(el.dataset.view===currentView) el.setAttribute('aria-current','page'); else el.removeAttribute('aria-current');
  });
  if(currentView==='home') {
    content.innerHTML=header('WORKSPACE / OVERVIEW','Workspace overview','Your workflows and recent runs, in one place.')+
      `<hr class="content-rule"><h4 class="section-title">Workflows</h4><button class="workflow-row" data-view="canvas"><span class="row-icon" aria-hidden="true">◇</span><span class="row-main"><strong>Weekly research brief</strong><small>Research → Write → Approval</small></span><span class="arrow" aria-hidden="true">↗</span></button>
      <hr class="content-rule"><h4 class="section-title">Recent runs</h4><button class="run-row" data-view="run"><span class="row-icon" aria-hidden="true">◷</span><span class="row-main"><strong>Run #1042</strong><small>Weekly research brief · Today</small></span>${status()}<span class="arrow" aria-hidden="true">↗</span></button>`;
  } else if(currentView==='canvas') {
    content.innerHTML=header('WORKSPACE / WORKFLOW CANVAS','Weekly research brief','A three-step workflow for preparing the weekly brief.',`<button class="sub-button" data-view="run">Inspect run ↗</button>`)+
      `<div class="canvas" aria-label="Workflow steps">${nodes.map(([name],i)=>`${i?'<span class="connector" aria-hidden="true"></span>':''}<button class="node${i===selectedNode?' active':''}" data-node="${i}" aria-pressed="${i===selectedNode}"><small>STEP 0${i+1}</small><strong>${name}</strong></button>`).join('')}</div>
      <div class="detail-box"><div class="section-label">STEP 0${selectedNode+1}</div><h4>${nodes[selectedNode][0]}</h4><p class="muted">${nodes[selectedNode][1]}</p></div>`;
  } else {
    content.innerHTML=header('WORKSPACE / RUN INSPECTOR','Run #1042','Weekly research brief',status())+
      `<div class="metrics"><div class="metric"><small>Duration</small><strong>12.4s</strong></div><div class="metric"><small>Tokens</small><strong>3,840</strong></div><div class="metric"><small>Steps</small><strong>3</strong></div></div>
      <hr class="content-rule"><h4 class="section-title">Execution timeline</h4><div class="timeline"><div class="timeline-row"><i></i>Research <span class="muted">· Complete</span></div><div class="timeline-row"><i></i>Write <span class="muted">· Complete</span></div><div class="timeline-row ${approved?'':'wait'}"><i></i>Approval <span class="muted">· ${approved?'Complete':'Awaiting review'}</span></div></div>
      <hr class="content-rule"><button class="${approved?'sub-button':'action-button'}" data-approve>${approved?'Reset preview':'Approve run'}</button> <button class="sub-button" data-view="canvas">View workflow</button>`;
  }
}
document.addEventListener('click',e=>{
  const view=e.target.closest('[data-view]');
  if(view) {currentView=view.dataset.view; render(); return;}
  const node=e.target.closest('[data-node]');
  if(node) {selectedNode=Number(node.dataset.node);render();content.querySelector(`[data-node="${selectedNode}"]`).focus();return;}
  if(e.target.closest('[data-approve]')) {approved=!approved;render();return;}
  const auth=e.target.closest('[data-auth]');
  if(auth) {document.querySelector('#dialog-title').textContent=auth.dataset.auth;dialog.showModal();return;}
  if(e.target.closest('.dialog-close')) dialog.close();
  if(e.target.closest('#dialog-explore')) {dialog.close();currentView='home';render();document.querySelector('#workspace').scrollIntoView();}
});
dialog.addEventListener('click',e=>{if(e.target===dialog) dialog.close();});
const story=document.querySelector('.story'), layers=[...diagram.querySelectorAll('.glass-layer')];
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let scheduled=false;
function updateStory() {
  scheduled=false;
  const range=story.offsetHeight-document.querySelector('.hero-stage').offsetHeight;
  const progress=range>0?Math.max(0,Math.min(1,(window.scrollY-story.offsetTop+76)/range)):0;
  const p=reduced.matches?0:progress;
  layers.forEach(el=>{const i=Number(el.dataset.layer);el.setAttribute('transform',`translate(0 ${i*p*15})`);});
  const pulse=project(.22+p*.56,.50,-19);
  diagram.querySelector('#flow-pulse').setAttribute('cx',pulse[0]);
  diagram.querySelector('#flow-pulse').setAttribute('cy',pulse[1]);
  const step=p<.32?0:p<.68?1:2;
  document.querySelector('#story-number').textContent=`0${step+1}`;
  document.querySelector('#progress-fill').style.width=`${(step+1)*100/3}%`;
  document.querySelector('#story-caption').textContent=['01 / Design the flow','02 / Execute each step','03 / Review the run'][step];
}
window.addEventListener('scroll',()=>{if(!scheduled){scheduled=true;requestAnimationFrame(updateStory);}},{passive:true});
window.addEventListener('resize',updateStory);
document.querySelector('#story-link').addEventListener('click',e=>{
  e.preventDefault();
  if(reduced.matches || innerWidth<=650) diagram.scrollIntoView({block:'center'});
  else window.scrollTo({top:story.offsetTop+(story.offsetHeight-innerHeight)*.48,behavior:'smooth'});
});
render();updateStory();
