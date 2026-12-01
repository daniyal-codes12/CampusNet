/* Settings: profile, preferences, password, remove demo data */
guard(async()=>{const s=await api('/settings');
  $('#pn').value=s.profile.full_name;$('#pe').value=s.profile.email;$('#pr').value=s.profile.role;$('#th').value=s.prefs.theme;
  ['alerts','offline','weekly'].forEach(k=>$('#n_'+k).checked=s.prefs[k])});
$('#sv').onclick=()=>guard(async()=>{
  const body={profile:{full_name:$('#pn').value,email:$('#pe').value,role:$('#pr').value},prefs:{theme:$('#th').value,alerts:$('#n_alerts').checked,offline:$('#n_offline').checked,weekly:$('#n_weekly').checked}};
  if($('#pw1').value||$('#pw0').value)body.password={current:$('#pw0').value,new:$('#pw1').value};
  await api('/settings',{method:'PUT',body});localStorage.setItem('cn_theme',body.prefs.theme);toast('Settings saved');setTimeout(()=>location.reload(),700)});
$('#rd').onclick=()=>{if(confirm('Delete all demo devices, demo departments and demo activity? Your own records are kept.'))guard(async()=>{const r=await api('/demo',{method:'DELETE'});toast(r.removed_devices+' demo devices removed')})};
