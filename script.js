/* CampusNet shared code: API helper, layout (top bar + sidebar), pop-up forms, toasts, small utilities */
const PAGE=document.body.dataset.page;
const NAV=[['index','Dashboard','speedometer2'],['devices','Devices Management','pc-display'],['departments','Departments','building'],['network','Network Monitoring','activity'],['ip-calculator','IP Calculator','calculator'],['topology','Network Topology','diagram-3'],['reports','Reports','file-earmark-bar-graph'],['settings','Settings','gear']];
const TYPES=['Workstation','Server','Router','Switch','Access Point','Printer'];
const $=(s,r=document)=>r.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ago=t=>{if(!t)return'-';const m=Math.round((Date.now()-new Date(t))/6e4);return m<1?'Just now':m<60?m+' min ago':m<1440?Math.round(m/60)+' h ago':Math.round(m/1440)+' d ago'};
const fmt=t=>new Date(t).toLocaleString([],{dateStyle:'medium',timeStyle:'short'});
const demoTag=x=>x?'<span class="tag" title="Demo data, not a real network result">Demo</span>':'';

// Talk to the Flask backend. Throws Error(message) so pages can show it.
async function api(path,opt={}){
  const method=opt.method||'GET',o={method,credentials:'same-origin',headers:{}};
  if(method!=='GET'&&method!=='DELETE'){o.headers['Content-Type']='application/json';o.body=JSON.stringify(opt.body||{})}
  let r;try{r=await fetch('/api'+path,o)}catch(e){throw new Error('Cannot reach the server. Is app.py running?')}
  const d=await r.json().catch(()=>({}));
  if(r.status===401&&PAGE!=='login'){location.href='login.html';throw new Error('Please sign in.')}
  if(!r.ok)throw new Error(d.error||'Request failed ('+r.status+')');
  return d;
}
const guard=async f=>{try{await f()}catch(e){toast(e.message)}};

function toast(m){let t=$('#toast');if(!t){t=document.createElement('div');t.id='toast';document.body.append(t)}t.textContent=m;t.hidden=false;clearTimeout(t.h);t.h=setTimeout(()=>t.hidden=true,3200)}
// Pop-up form. fields: [key,label,type,options]. onSave may be async; return/throw an error message to keep the form open.
function modal(title,fields,vals,onSave){
  const d=document.createElement('dialog');
  d.innerHTML=`<form><h3>${title}</h3>${fields.map(([k,l,t,o])=>`<label>${l}${t==='select'?`<select name="${k}">${o.map(x=>`<option ${x===vals[k]?'selected':''}>${esc(x)}</option>`).join('')}</select>`:`<input name="${k}" value="${esc(vals[k])}" required>`}</label>`).join('')}<p class="err"></p><div class="row"><button type="button" class="btn ghost">Cancel</button><button class="btn">Save</button></div></form>`;
  document.body.append(d);d.showModal();
  const close=()=>{d.close();d.remove()};$('.ghost',d).onclick=close;
  $('form',d).onsubmit=async e=>{e.preventDefault();const b=$('.btn:not(.ghost)',d);b.disabled=true;
    try{const r=await onSave(Object.fromEntries(new FormData(e.target)));if(r)$('.err',d).textContent=r;else close()}catch(x){$('.err',d).textContent=x.message}b.disabled=false};
}

/* ---------- layout on every page except login ---------- */
if(PAGE!=='login'){
  document.documentElement.dataset.theme=localStorage.getItem('cn_theme')||'light';
  const nav=NAV.map(([f,l,i])=>`<a href="${f}.html" class="${f===PAGE?'on':''}"><i class="bi bi-${i}"></i>${l}</a>`).join('');
  $('main').insertAdjacentHTML('beforebegin',`<header id="top"><button id="burger" aria-label="Menu"><i class="bi bi-list"></i></button><a class="brand" href="index.html"><i class="bi bi-diagram-3-fill"></i> CampusNet</a><form id="gs"><i class="bi bi-search"></i><input placeholder="Search devices..."></form><span class="date">${new Date().toLocaleDateString([],{weekday:'short',month:'short',day:'numeric',year:'numeric'})}</span><button class="ib" id="bell" title="Alerts in the last 24 hours"><i class="bi bi-bell"></i><b hidden>0</b></button><div class="me"><span class="av">A</span><span class="mn"><span id="un">Admin</span><small id="ur"></small></span></div><button class="ib" id="out" title="Sign out"><i class="bi bi-box-arrow-right"></i></button></header><aside id="side">${nav}</aside><div id="veil"></div>`);
  $('#burger').onclick=$('#veil').onclick=()=>document.body.classList.toggle('nav');
  $('#gs input').value=new URLSearchParams(location.search).get('q')||'';
  $('#gs').onsubmit=e=>{e.preventDefault();const q=$('#gs input').value;if(PAGE==='devices'){$('#q').value=q;$('#q').dispatchEvent(new Event('input'))}else location.href='devices.html?q='+encodeURIComponent(q)};
  $('#out').onclick=()=>guard(async()=>{await api('/logout',{method:'POST'});location.href='login.html'});
  $('#bell').onclick=()=>location.href='reports.html';
  guard(async()=>{const u=await api('/me');$('#un').textContent=u.full_name;$('#ur').textContent=u.role;$('.av').textContent=u.full_name[0];
    localStorage.setItem('cn_theme',u.prefs.theme);document.documentElement.dataset.theme=u.prefs.theme;
    if(u.alerts_24h){$('#bell b').hidden=false;$('#bell b').textContent=u.alerts_24h}});
}
