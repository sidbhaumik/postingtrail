const decisionTimeline=(()=>{
 const cache=new Map()
 let current
 // Use the same names as the rest of the app where both describe the same result.
 const names={Exact:'Matched',Blocked:'Data blocked','Possible duplicate':'Ambiguous link'}
 const good=['Exact','Split posting','Combined posting','Reposted']
 const notes={Blocked:'The delivery was not verified, so no conclusion was drawn.',
  'Missing posting':'The delivery was complete and the cutoff had passed, but no posting was found.',
  Pending:'No posting yet. The cutoff had not passed.',Exact:'One posting matched the cleared amount.',
  'Amount mismatch':'The posting and clearing amounts differed.',
  'Possible duplicate':'Two postings had the same amount. The amount alone cannot show which one belongs.',
  'Source conflict':'The source sent two different versions of the same record.'}
 const label=v=>names[v.outcome]||v.outcome
 const color=v=>good.includes(v.outcome)?'good':v.outcome==='Missing posting'?'bad':v.outcome==='Pending'?'':'warn'
 const clock=ms=>new Date(ms).toLocaleString('en-US',{timeZone:'America/Chicago',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'})+' CT'
 function changes(old,now){
  if(!old)return 'First decision'
  const before=new Map((old.postings||[]).map(p=>[p.id,p])),after=new Map((now.postings||[]).map(p=>[p.id,p]))
  const said=[]
  for(const p of after.values()){
   const was=before.get(p.id)
   if(!was)said.push(p.id+' arrived for '+money(p.cents))
   else if(was.cents!==p.cents)said.push(p.id+' corrected from '+money(was.cents)+' to '+money(p.cents))
   else if(was.revision!==p.revision)said.push(p.id+' was revised')
  }
  for(const p of before.values())if(!after.has(p.id))said.push(p.id+' was withdrawn')
  return said.join(' · ')||now.cause
 }
 function body(x,state){
  if(state.pending)return '<p role=status>Reading decision history…</p>'
  if(state.error)return '<p role=alert>Decision history unavailable.</p><button onclick="decisionTimeline.retry()">Retry</button>'
  if(!state.ready)return '<p>Not set up in this workspace. Run the corrections demo to create it.</p>'
  const all=state.versions
  if(!all.length)return '<p>The corrections demo does not include this purchase. Try TXN-104829, 104830, 104831 or 104833.</p>'
  const at=Date.parse(x.as_of)
  const shown=all.find(v=>v.known_from<=at&&(v.known_to==null||at<v.known_to))
  const agrees=!shown||(label(shown)===reasons[x.status]&&shown.cleared===x.cents&&String(shown.account_id)===String(x.account_id))
  return (agrees?'':'<p class="tag warn" role=alert>This history disagrees with the snapshot. Check the source records.</p>')+
   '<ol class=timeline>'+all.map((v,i)=>{
    const now=v===shown,later=v.known_from>at
    return `<li ${now?'class=now aria-current="step"':later?'class=later':''}><div>${tag(label(v),color(v))} <b>${clock(v.known_from)}</b>${now?' '+tag('Run 0'+x.run_id+' saw this'):later?' <small>Learned after Run 0'+x.run_id+'</small>':''}</div>
     <p>${esc(notes[v.outcome]||'')}</p><small>${esc(changes(all[i-1],v))} · Cleared ${money(v.cleared)} · Posted ${money(v.posted)}</small></li>`
   }).join('')+'</ol>'
 }
 function paint(){
  const node=document.getElementById('decisionTimeline')
  if(node&&current&&node.dataset.ref===current.purchase_ref)node.innerHTML=body(current,cache.get(current.purchase_ref))
 }
 async function read(ref){
  const state={pending:true}
  cache.set(ref,state)
  try{
   const response=await fetch('/api/timeline',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ref}),signal:AbortSignal.timeout(180000)})
   if(!response.ok)throw Error(response.status)
   Object.assign(state,await response.json())
  }catch{state.error=true}
  state.pending=false
  if(cache.get(ref)===state)paint()
 }
 return {
  panel(x){
   current=x
   if(!cache.has(x.purchase_ref))read(x.purchase_ref)
   return `<div class=box><h2>What we knew, and when</h2><small>Every decision is kept, even after a late or corrected file changes it.</small><div id=decisionTimeline data-ref="${esc(x.purchase_ref)}" aria-live=polite>${body(x,cache.get(x.purchase_ref))}</div></div>`
  },
  retry(){if(current){read(current.purchase_ref);paint()}},
  clear(){cache.clear()}
 }
})()
