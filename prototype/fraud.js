// One Gold replay at a time. Shared devices are explicit exercise inputs only.
const fraudDesk=(()=>{
 const simulated=new Map(['104900','104918','104917','104831'].map(id=>['TXN-'+id,'SIM-07']))
 const unique=(rows,key)=>new Set(rows.map(x=>x[key])).size
 const total=rows=>rows.reduce((s,r)=>s+r.amount_cents,0)
 const stamp=r=>Date.parse(r.event_at)
 const clock=r=>new Date(stamp(r)).toISOString().slice(0,19).replace('T',' ')
 let demo=true,scope='customer',windowMinutes=30,initialized=false
 function analyze(rows,x,enabled,minutes){
  const device=enabled&&simulated.get(x.purchase_ref)
  const at=stamp(x)
  const history=rows.filter(r=>r.run_id===x.run_id&&stamp(r)<=at).sort((a,b)=>stamp(b)-stamp(a))
  const same=k=>history.filter(r=>x[k]!=null&&x[k]!==''&&r[k]===x[k])
  const links={customer:same('customer_id'),merchant:same('merchant_id'),card:same('card_id'),
   account:same('account_id'),device:device?history.filter(r=>simulated.get(r.purchase_ref)===device):[]}
  const recent=Object.fromEntries(Object.entries(links).map(([k,v])=>[k,v.filter(r=>at-stamp(r)<=minutes*60000)]))
  const people=unique(links.device,'customer_id')
  const flags=[]
  if(people>=2)flags.push(['Shared device',people+' distinct customers on '+device+' through this authorization','device'])
  if(recent.device.length>=3)flags.push(['Device velocity',recent.device.length+' authorizations in '+minutes+' min including this event','device'])
  if(recent.card.length>=2)flags.push(['Card velocity',recent.card.length+' authorizations in '+minutes+' min including this event','card'])
  if(recent.merchant.length>=5)flags.push(['Merchant activity',recent.merchant.length+' authorizations in '+minutes+' min including this event','merchant'])
  return {links,recent,flags,device,people}
 }
 function initialize(rows){
  if(initialized)return
  const i=rows.findIndex(r=>r.purchase_ref==='TXN-104831')
  if(i>=0){selected=i;scope='device'}
  initialized=true
 }
 function start(index){
  initialized=true
  scope='customer'
  go(15,index)
 }
 function example(){
  demo=true;windowMinutes=30
  const i=records(run).findIndex(r=>r.purchase_ref==='TXN-104831')
  if(i>=0){scope='device';initialized=true;go(15,i)}
 }
 function pick(k){
  scope=k;draw()
  document.getElementById('linkedPurchases')?.scrollIntoView({block:'nearest'})
 }
 function lookup(value){
  const q=value.trim().toLowerCase()
  const rows=records(run)
  const options=document.getElementById('fraudResults')
  const hits=rows.filter(r=>[r.purchase_ref,r.display_alias,r.customer_id,r.account_id,r.card_id,r.suffix,r.merchant_id,r.merchant_name].some(v=>String(v).toLowerCase().includes(q)))
  options.innerHTML=!q?'':hits.length?hits.map(r=>`<button onclick="fraudDesk.start(${r.i})">${esc(r.purchase_ref)} · C-${esc(r.customer_id)} · ${esc(r.merchant_name)}</button>`).join(' '):'<p>No matching purchases in this run.</p>'
 }
 function graph(x,a){
  const nodes=[
   ['customer',106,51,'Customer',x.customer_id],['account',362,51,'Account',x.account_id],
   ['card',618,51,'Card','•• '+x.suffix],['merchant',106,194,'Merchant','M-'+x.merchant_id],
   ['device',618,194,'Simulated device',a.device||'Unavailable']]
  return `<svg viewBox="0 0 724 250" style="width:100%;min-width:530px" role="group" aria-label="Relationships for selected authorization">
   <path d="M106 51H618L362 194H106" stroke="#7996ac" stroke-width="2" fill="none"/>
   ${a.device?'<path d="M362 194H618" stroke="#b36b14" stroke-width="2" stroke-dasharray="6 5"/>':''}
   <rect x="267" y="157" width="190" height="74" rx="12" fill="#102f48"/>
   <g text-anchor="middle" font-size="14"><text x="362" y="187" fill="#92e5da">${esc(x.purchase_ref)}</text><text x="362" y="210" fill="white">${money(x.amount_cents)}</text>
   ${nodes.map(([k,c,y,name,label])=>`<g transform="translate(${c} ${y})" role="button" tabindex="0" style="cursor:pointer" onclick="fraudDesk.pick('${k}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();fraudDesk.pick('${k}')}">
    <rect x="-95" y="-37" width="190" height="74" rx="12" fill="${scope===k?'#d9f5ef':'#f6f9fc'}" stroke="${scope===k?'#08776e':'#b4c8d7'}" stroke-width="2"/>
    <text y="-10" fill="#415b72">${name}</text><text y="14" fill="#102f48" font-weight="600">${esc(label)} · ${a.links[k].length} tx</text></g>`).join('')}</g></svg>`
 }
 function render(rows,index){
  const x=rows[index],a=analyze(rows,x,demo,windowMinutes)
  const linked=a.links[scope]
  const profile=(title,k,subtitle,other,key)=>`<div class=box><section><h2>${title} 360°</h2><button onclick="fraudDesk.pick('${k}')">Explore</button></section>
   <b>${esc(subtitle)}</b><p>${a.links[k].length} purchases · ${money(total(a.links[k]))} · ${unique(a.links[k],key)} ${other}</p>
   <small>${a.recent[k].length} in the last ${windowMinutes} min · ${money(total(a.recent[k]))}</small></div>`
  view.innerHTML=`<section><div><h1>Fraud intelligence</h1><p>Gold replay 0${run+1} · ${esc(clock(x))} UTC · Synthetic USD purchases</p></div>
   <div class=row><button onclick="load()">Refresh</button><button class=primary onclick="fraudDesk.example()">Shared device demo</button></div></section>
   <div class=box><div class=row>
   <select aria-label="Investigate purchase" style="max-width:100%" onchange="fraudDesk.start(+this.value)">${rows.map((r,i)=>`<option value="${i}" ${index===i?'selected':''}>${esc(r.purchase_ref)} · ${esc(r.merchant_name)} · ${money(r.amount_cents)}</option>`).join('')}</select>
   <button onclick="go(4,selected)">Transaction 360° →</button>
   <select aria-label="Velocity window" onchange="fraudDesk.interval(+this.value)">${[10,30,60].map(n=>`<option value="${n}" ${n===windowMinutes?'selected':''}>${n} minutes</option>`).join('')}</select>
   <label><input type=checkbox ${demo?'checked':''} onchange="fraudDesk.toggle(this.checked)"> Simulate device links</label></div>
   <p><input type=search aria-label="Find entity" style="width:100%" placeholder="Find customer, account, card, merchant or purchase" oninput="fraudDesk.lookup(this.value)"></p>
   <div id=fraudResults style="max-height:145px;overflow:auto" aria-live=polite></div>
   <small>Through the selected authorization only. Device IDs are simulated for four purchases. Missing device data cannot rule out sharing.</small></div>
   <div class=grid><div class=box style="min-width:0;overflow:auto"><h2>Relationship map</h2>${graph(x,a)}<small>Select a node to inspect its purchases. Solid links use issuer IDs. Dashed links are simulated.</small></div>
   <div class=box><section><h2>Review indicators</h2>${tag(a.flags.length+' triggered',a.flags.length?'warn':'')}</section>
   ${a.flags.map(([name,why,k])=>`<section><div><b>${name}</b><p>${esc(why)}</p></div><button onclick="fraudDesk.pick('${k}')">Evidence</button></section>`).join('')||'<p>No configured thresholds reached in the available history.</p>'}
   <details><summary>How indicators work</summary><p>Shared device across at least two customers. Within the selected window, thresholds are three device transactions, two card transactions or five merchant transactions. The current purchase counts.</p></details>
   <small>Illustrative review rules. Shared identifiers and frequent activity alone do not establish fraud.</small></div></div>
   <div class=grid>${profile('Customer','customer',x.display_alias,'merchants','merchant_id')}${profile('Merchant','merchant',x.merchant_name+' · '+x.category,'customers','customer_id')}</div>
   <div class=box id=linkedPurchases style="overflow:auto"><h2>Linked purchases · ${esc(scope)} · ${linked.length}</h2>
   ${linked.length?`<table><tr><th>Authorization · UTC</th><th>Customer</th><th>Card</th><th>Merchant</th><th>Value</th><th>Investigate</th></tr>
   ${linked.map(r=>`<tr><td>${esc(clock(r))}<br>${a.recent[scope].includes(r)?tag('In window','good'):''}</td><td>${esc(r.customer_id)}</td><td>•• ${esc(r.suffix)}</td><td>${esc(r.merchant_name)}</td><td>${money(r.amount_cents)}</td><td><button onclick="fraudDesk.start(${r.i})">${esc(r.purchase_ref)}</button> <button onclick="go(4,${r.i})">360°</button></td></tr>`).join('')}</table>`:'<p>No device evidence for this purchase.</p>'}</div>`
 }
 return {render,analyze,start,example,pick,initialize,lookup,interval(n){windowMinutes=n;draw()},toggle(v){demo=v;draw()}}
})()
