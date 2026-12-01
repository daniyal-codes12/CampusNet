/* Sample campus topology drawn as SVG: nodes [id,label,x,y,color], links [from,to] */
const N=[['r','Main Router',450,40,'#2563eb'],['c','Core Switch',450,140,'#0891b2'],['s1','Web Server',170,140,'#7c3aed'],['s2','Database Server',730,140,'#7c3aed'],
['d1','CS Switch',150,260,'#0e7490'],['d2','Engineering Switch',450,260,'#0e7490'],['d3','Library Switch',750,260,'#0e7490'],
['l1','CS Lab 1',80,370,'#16a34a'],['l2','CS Lab 2',220,370,'#16a34a'],['l3','Engineering Lab',450,370,'#16a34a'],['l4','Library PCs',750,370,'#16a34a']];
const E=[['r','c'],['c','s1'],['c','s2'],['c','d1'],['c','d2'],['c','d3'],['d1','l1'],['d1','l2'],['d2','l3'],['d3','l4']];
const P=Object.fromEntries(N.map(n=>[n[0],n]));
let s='';
E.forEach(([a,b])=>s+=`<line x1="${P[a][2]}" y1="${P[a][3]}" x2="${P[b][2]}" y2="${P[b][3]}" stroke="#94a3b8" stroke-width="2"/>`);
N.filter(n=>n[0][0]==='l').forEach(n=>[-40,0,40].forEach(dx=>s+=`<line x1="${n[2]}" y1="${n[3]}" x2="${n[2]+dx}" y2="450" stroke="#94a3b8"/><rect x="${n[2]+dx-14}" y="450" width="28" height="22" rx="4" fill="#64748b"/>`)); // connected computers
N.forEach(([id,l,x,y,c])=>s+=`<rect x="${x-62}" y="${y-18}" width="124" height="36" rx="10" fill="${c}"/><text x="${x}" y="${y+4}">${l}</text>`);
$('#map').innerHTML=`<svg viewBox="0 0 900 500" role="img" aria-label="Campus network topology">${s}</svg>`;
