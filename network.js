/* Network Monitoring: REAL ping run by the server's system ping command */
const hist=async()=>{const r=await api('/ping/history');
  $('#hist').innerHTML=r.items.map(x=>`<tr><td>${fmt(x.ts)}</td><td>${esc(x.target)}</td><td><span class="pill ${x.reachable?'Online':'Offline'}">${x.reachable?'Online':'Offline'}</span></td><td>${x.rtt_ms?x.rtt_ms+' ms':'-'}</td></tr>`).join('')||'<tr><td colspan=4>No tests yet.</td></tr>'};
$('#go').onclick=()=>guard(async()=>{
  const ip=$('#ip').value.trim();$('#go').disabled=true;$('#res').textContent='Pinging '+ip+' (up to 8 seconds)...';
  try{const r=await api('/ping',{method:'POST',body:{ip}});
    $('#res').innerHTML=`<span class="pill ${r.reachable?'Online':'Offline'}">${r.reachable?'Online':'Offline'}</span> ${r.reachable?(r.rtt_ms?r.rtt_ms+' ms response time':'Reply received'):'No reply (host down, blocked, or unreachable)'}`;await hist()}
  catch(e){$('#res').innerHTML=`<span class="err">${esc(e.message)}</span>`}
  $('#go').disabled=false});
guard(async()=>{await hist();const s=await api('/stats');
  $('#ind').innerHTML=s.by_type.map(t=>`<div class="li"><span><span class="dot" style="background:var(--${t.offline?'bad':t.online?'ok':'mu'})"></span>${esc(t.label)}s</span><span class="mu">${t.online} online / ${t.offline} offline</span></div>`).join('')||'<p class="mu">No devices yet.</p>';
  $('#ind-note').textContent=s.demo_devices?`Includes ${s.demo_devices} demo devices with sample statuses.`:'Last recorded status of each device.'});
