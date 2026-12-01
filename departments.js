/* Departments: list, add, edit, delete (server blocks deleting a department that still has devices) */
let ds=[];
const F=[['code','Department ID (e.g. CS)','text'],['name','Department name','text'],['location','Location','text'],['head','Department head','text']];
const draw=async()=>{ds=(await api('/departments')).items;
  $('#tb').innerHTML=ds.map(d=>`<tr><td>${esc(d.code)}</td><td>${esc(d.name)}${demoTag(d.is_demo)}</td><td>${esc(d.location)}</td><td>${d.devices}</td><td>${esc(d.head)}</td><td class="act"><button data-e="${d.id}" title="Edit"><i class="bi bi-pencil"></i></button><button data-d="${d.id}" title="Delete"><i class="bi bi-trash"></i></button></td></tr>`).join('')};
const form=d=>modal(d?'Edit department':'Add department',F,d||{},async v=>{await api(d?'/departments/'+d.id:'/departments',{method:d?'PUT':'POST',body:v});toast('Department saved');guard(draw)});
$('#add').onclick=()=>form();
$('#tb').onclick=e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.e)return form(ds.find(x=>x.id==b.dataset.e));
  const d=ds.find(x=>x.id==b.dataset.d);
  if(confirm(`Delete ${d.name}?`))guard(async()=>{await api('/departments/'+d.id,{method:'DELETE'});toast('Department deleted');await draw()})};
guard(draw);
