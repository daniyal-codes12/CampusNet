/* IPv4 subnet calculator: the calculation runs on the server (POST /api/subnet) */
$('#go').onclick=async()=>{$('#er').textContent='';
  try{const r=await api('/subnet',{method:'POST',body:{ip:$('#ip').value,mask:$('#mk').value}});
    $('#out').innerHTML=[['Network address',r.network],['Subnet mask',`${r.mask} (/${r.prefix})`],['Wildcard mask',r.wildcard],['Broadcast address',r.broadcast],['First usable IP',r.first],['Last usable IP',r.last],['Total usable hosts',r.hosts.toLocaleString()]].map(([k,v])=>`<tr><th>${k}</th><td>${v}</td></tr>`).join('')}
  catch(e){$('#er').textContent=e.message;$('#out').innerHTML=''}};
$('#go').click();
