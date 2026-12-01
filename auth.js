/* Login form */
$('#f').onsubmit=async e=>{e.preventDefault();$('#er').textContent='';
  try{await api('/login',{method:'POST',body:{username:$('#u').value,password:$('#p').value}});location.href='index.html'}
  catch(x){$('#er').textContent=x.message}};
