/* Dashboard: everything comes from GET /api/stats */
guard(async()=>{
  const s=await api('/stats');
  $('#stats').innerHTML=[['Total Devices',s.total,'pc-display','b'],['Online Devices',s.online,'wifi','g'],['Offline Devices',s.offline,'wifi-off','r'],['Total Departments',s.departments,'building','c']].map(([l,v,i,c])=>`<div class="card stat"><div class="ic ${c}"><i class="bi bi-${i}"></i></div><div><b>${v}</b><span>${l}</span></div></div>`).join('');
  $('#note').innerHTML=s.demo_devices?`<p class="demo">${s.demo_devices} of ${s.total} devices are demo data. Their statuses are samples, not live results. Use the Ping button on the Devices page for real checks, or remove demo data in Settings.</p>`:'';
  $('#ov').innerHTML=s.by_type.map(t=>`<div class="li"><span><span class="dot" style="background:var(--${t.offline?'bad':'ok'})"></span>${esc(t.label)}s</span><span class="mu">${t.online} online / ${t.offline} offline / ${t.count} total</span></div>`).join('')||'<p class="mu">No devices yet.</p>';
  $('#hl').innerHTML=s.health===null?'<p class="mu">No online/offline statuses recorded yet.</p>':`<b style="font-size:30px">${s.health}%</b> <span class="pill ${s.health>=85?'ok':'bad'}">${s.health>=90?'Excellent':s.health>=85?'Good':'Needs attention'}</span><div class="meter"><i style="width:${s.health}%"></i></div><span class="mu">${s.online} of ${s.online+s.offline} devices with a known status are online</span>`;
  new Chart($('#c1'),{type:'doughnut',data:{labels:['Online','Offline','Unknown'],datasets:[{data:[s.online,s.offline,s.unknown],backgroundColor:['#06b6d4','#ef4444','#94a3b8']}]}});
  new Chart($('#c2'),{type:'bar',data:{labels:s.by_dept.map(d=>d.label.split(' - ')[0]),datasets:[{label:'Devices',data:s.by_dept.map(d=>d.count),backgroundColor:'#2563eb',borderRadius:6}]},options:{plugins:{legend:{display:false}}}});
  $('#act').innerHTML=s.activity.map(a=>`<tr><td>${ago(a.ts)}</td><td>${esc(a.message)}${demoTag(a.is_demo)}</td><td><span class="pill ${a.level}">${a.level==='info'?'Info':'Alert'}</span></td></tr>`).join('');
  $('#rec').innerHTML=s.recent.map(d=>`<tr><td>${esc(d.name)}${demoTag(d.is_demo)}</td><td>${esc(d.ip)}</td><td><span class="pill ${d.status}">${d.status}</span></td></tr>`).join('');
});
