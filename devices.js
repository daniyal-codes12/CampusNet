/* Devices Management: list/search/filter/paging, add, edit, delete, real ping */
let rows=[],depts=[],page=1,per=25,timer;
const F=()=>[['name','Device name','text'],['ip','IP address','text'],['mac','MAC address','text'],['type','Device type','select',TYPES],['dept','Department','select',depts.map(d=>d.code)],['status','Status','select',['Online','Offline','Unknown']]];
async function draw(){
  const p=new URLSearchParams({q:$('#q').value,dept:$('#fd').value,status:$('#fs').value,page,per_page:per});
  const r=await api('/devices?'+p);rows=r.items;
  if(!rows.length&&r.total&&page>1){page--;return draw()}
  $('#tb').innerHTML=rows.map(d=>`<tr><td>${esc(d.name)}${demoTag(d.is_demo)}</td><td>${esc(d.ip)}</td><td>${esc(d.mac)}</td><td>${esc(d.type)}</td><td>${esc(d.dept)}</td><td><span class="pill ${d.status}">${d.status}</span></td><td>${ago(d.last_seen)}</td><td class="act"><button data-p="${d.id}" title="Ping this device"><i class="bi bi-broadcast"></i></button><button data-e="${d.id}" title="Edit"><i class="bi bi-pencil"></i></button><button data-d="${d.id}" title="Delete"><i class="bi bi-trash"></i></button></td></tr>`).join('')||'<tr><td colspan=8>No devices match your filters.</td></tr>';
  const pages=Math.max(1,Math.ceil(r.total/per));
  $('#cnt').textContent=`${r.total} matching devices. Page ${page} of ${pages}.`;
  $('#prev').disabled=page<=1;$('#next').disabled=page>=pages;
}
function form(d){
  if(!depts.length)return toast('Add a department first.');
  modal(d?'Edit device':'Add device',F(),d||{type:'Workstation',dept:depts[0].code,status:'Unknown'},async v=>{
    await api(d?'/devices/'+d.id:'/devices',{method:d?'PUT':'POST',body:v});toast('Device saved');guard(draw)})}
$('#add').onclick=()=>form();
$('#tb').onclick=e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.e)return form(rows.find(x=>x.id==b.dataset.e));
  if(b.dataset.p)return guard(async()=>{b.disabled=true;toast('Pinging...');const r=await api('/devices/'+b.dataset.p+'/ping',{method:'POST'});
    toast(r.reachable?`${r.device.name} replied${r.rtt_ms?' in '+r.rtt_ms+' ms':''}`:`${r.device.name} did not reply`);await draw()});
  const d=rows.find(x=>x.id==b.dataset.d);
  if(confirm(`Delete ${d.name}? This cannot be undone.`))guard(async()=>{await api('/devices/'+d.id,{method:'DELETE'});toast('Device deleted');await draw()})};
$('#q').addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>{page=1;guard(draw)},250)});
['#fd','#fs'].forEach(s=>$(s).addEventListener('change',()=>{page=1;guard(draw)}));
$('#prev').onclick=()=>{page--;guard(draw)};$('#next').onclick=()=>{page++;guard(draw)};
$('#q').value=new URLSearchParams(location.search).get('q')||'';
guard(async()=>{depts=(await api('/departments')).items;
  $('#fd').innerHTML='<option value="">All departments</option>'+depts.map(d=>`<option value="${esc(d.code)}">${esc(d.code)}</option>`).join('');await draw()});
