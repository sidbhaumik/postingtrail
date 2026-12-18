// Loaded with the hosted case desk. All saved decisions come from Lakebase.
function createRuleEditor(api,local,active){
 let data,restore=null,busy=false
 const title='<section><div><h1>Workflow policies</h1><p>Lakebase · Case assignment and SLA rules</p></div><button onclick="ops.open()">Back to cases</button></section>'
 const field=(name,label,value,max=43200,optional=false,step=1)=>`<label>${esc(label)}<br><input style="width:120px" type=number name="${name}" min="${step}" max="${max}" step="${step}" value="${value}" ${optional?'':'required'} placeholder="Default"></label>`
 function editor(p){
  return `<div class=box><h2>Deadlines</h2><p>Elapsed minutes from opening. The shortest applicable deadline wins.</p>
   <div class=row>${[1,2,3].map(n=>field('p'+n,'P'+n+' minutes',p.minutes[n])).join('')}
   ${field('warning','Warn at %',p.warning,99)}
   ${field('gap','Gap ≥ USD',p.thresholdCents/100,1e9,false,.01)}
   ${field('high','High gap min',p.highMinutes)}</div>
   <h3>Exception limits</h3><p>Leave blank to use the normal deadline. Historical and replay labels are matched exactly.</p>
   <div class=row>${data.types.map((type,i)=>field('e'+i,type,p.exceptions[type]??'',43200,true)).join('')}</div></div>
   <div class=box><h2>Assignment</h2><p>Set a soft limit per queue. If everyone available is full, work still routes and is flagged as overflow. Blank means unlimited.</p>
   ${data.roster.map((a,i)=>`<div class=line><div class=row><b>${esc(a)}</b>
    <label><input name="a${i}" type=checkbox ${p.unavailable.includes(a)?'':'checked'}> Available</label>
    ${field('c'+i,'Capacity',p.capacity[a]??'',1000000,true)}</div>
    <p>Specialties</p><div class=row>${data.types.map((type,j)=>`<label><input type=checkbox name="s${i}_${j}" ${p.skills[a]?.includes(type)?'checked':''}> ${esc(type)}</label>`).join('')}</div></div>`).join('')}</div>`
 }
 function collect(form){
  const f=new FormData(form),num=k=>Number(f.get(k))
  const p={minutes:{1:num('p1'),2:num('p2'),3:num('p3')},warning:num('warning'),thresholdCents:Math.round(num('gap')*100),highMinutes:num('high'),exceptions:{},capacity:{},skills:{},unavailable:[]}
  data.types.forEach((type,i)=>{if(num('e'+i))p.exceptions[type]=num('e'+i)})
  data.roster.forEach((a,i)=>{
   if(!f.has('a'+i))p.unavailable.push(a)
   if(num('c'+i))p.capacity[a]=num('c'+i)
   const skills=data.types.filter((_,j)=>f.has('s'+i+'_'+j))
   if(skills.length)p.skills[a]=skills
  })
  return p
 }
 function summary(p){
  return [Object.values(p.minutes).join(' / ')+' min',p.warning+'%',money(p.thresholdCents)+' → '+p.highMinutes+' min',
   Object.entries(p.exceptions).map(([k,v])=>k+' '+v+' min').join(', ')||'None',
   data.roster.map(a=>a+' · '+(p.unavailable.includes(a)?'Unavailable':'Available')+' · capacity '+(p.capacity[a]??'unlimited')+' · '+(p.skills[a]?.join(', ')||'Generalist')).join(' | ')]
 }
 function comparison(p){
  const old=summary(data.current.policy),next=summary(p)
  return `<table><tr><th>Rule</th><th>Active</th><th>Selected version</th></tr>${['P1 / P2 / P3','Warning','Gap threshold','Exceptions','Routing'].map((k,i)=>`<tr><td>${k}</td><td style="white-space:normal">${esc(old[i])}</td><td style="white-space:normal">${old[i]===next[i]?'Unchanged':'<b>'+esc(next[i])+'</b>'}</td></tr>`).join('')}</table>`
 }
 function impact(d){
  if(!d.count)return '<p>No historical cases available. Open the 90-day queue as an analyst to load exceptions.</p>'
  return `<h2>Historical impact · ${d.count} openings</h2><p>Simulated from an empty queue without closures. Compares deadlines and assignments, not expected resolution times.</p>
   <div class=row>${[['Shorter SLA',d.shorter],['Longer SLA',d.longer],['Earlier warning',d.earlier],['Reassigned',d.moved],['Proposed overflow',d.overflow]].map(([k,v])=>tag(k+' · '+v,v?'warn':'')).join('')}</div>
   <table><tr><th>Analyst</th><th>Active rules</th><th>Proposed rules</th></tr>${data.roster.map(n=>`<tr><td>${esc(n)}</td><td>${d.before[n]}</td><td>${d.after[n]}</td></tr>`).join('')}</table>`
 }
 function render(note=''){
  const {current,pending,maker,history}=data
  const chosen=history.find(h=>h.action==='Approved'&&h.version===restore)
  const edit=maker&&!pending,review=!maker&&pending
  const reason='<input style="width:100%;margin:14px 0" name=reason aria-label="Decision reason" maxlength=500 placeholder="Reason for this change or decision">'
  view.innerHTML=title+`<div class=box><section><h2>Active v${current.version} · ${esc(current.policy.revision)}</h2>${tag(pending?'Awaiting review · v'+pending.version:'Published',pending?'warn':'good')}</section>
    <p>Effective ${local(current.time)} · New cases only. Existing assignments and deadlines stay unchanged.</p>
    ${pending?'<p>Proposed by '+esc(pending.actor)+' · '+esc(pending.reason)+'</p>'+comparison(pending.policy):chosen?'<h3>Restore v'+restore+' as a new proposal</h3>'+comparison(chosen.policy):!maker?comparison(current.policy)+'<p>No proposals awaiting review.</p>':''}</div>
    <form id=rulesForm style="display:block">
    ${edit&&!chosen?editor(current.policy):''}
    <div id=ruleImpact class=box>${pending?impact(data.impact):edit?'Preview historical impact before submitting for review.':'Active rules apply to both operational queues.'}</div>
    <div class=box>${edit||review?reason:''}<div class=row>
    ${edit?'<button value="previewRules">Preview impact</button><button class=primary value="proposeRules" disabled>Submit for review</button>':''}
    ${review?'<button value="rejectRules">Reject proposal</button><button class=primary value="approveRules">Approve and activate</button>':''}
    <button type=button onclick="ops.rules()">Reload policies</button></div><p role=status id=ruleStatus>${esc(note)}</p></div></form>
    <div class=box><h2>Version history</h2>${history.map(h=>`<details class=line><summary>v${h.version} · ${h.action} · ${local(h.time)} · ${esc(h.actor)}</summary>
    <p>${esc(h.reason)}</p>${comparison(h.policy)}${edit&&h.action==='Approved'&&h.version!==current.version?`<button onclick="ops.rules(${h.version})">Restore v${h.version} for review</button>`:''}</details>`).join('')}</div>`
  const form=document.getElementById('rulesForm')
  const preview=document.getElementById('ruleImpact')
  const submit=form.querySelector('[value=proposeRules]')
  const status=document.getElementById('ruleStatus')
  let change=0
  form.oninput=e=>{
   if(submit&&e.target.name!=='reason'){
    change++
    submit.disabled=true
    preview.textContent='Rules changed. Preview again to update the comparison.'
   }
  }
  form.onsubmit=async e=>{
   e.preventDefault()
   if(busy||!e.submitter)return
   const op=e.submitter.value,reason=form.elements.reason.value.trim(),snapshot=change
   if(op!=='previewRules'&&!reason){status.textContent='Enter a reason before submitting.';return}
   busy=true
   status.textContent='Checking Lakebase…'
   try{
    const result=await api({op,base:data.base,reason,...(edit?chosen?{restore}:{policy:collect(form)}:{})})
    if(!form.isConnected||!active())return
    if(op==='previewRules'){
     if(snapshot!==change){status.textContent='Preview again to include your changes.';return}
     preview.innerHTML=impact(result.impact)+comparison(chosen?chosen.policy:collect(form))
     submit.disabled=false
     status.textContent='Preview only. No cases changed.'
    }else{
     data=result
     restore=null
     render('Decision recorded in version history.')
     scrollTo(0,0)
    }
   }catch(err){status.textContent=err.message}
   finally{busy=false}
  }
 }
 return async version=>{
  if(busy)return
  restore=version||null
  view.innerHTML=title+'<p id=loadingRules>Loading workflow versions…</p>'
  const loading=document.getElementById('loadingRules')
  try{
   const result=await api({op:'rules'})
   if(!loading.isConnected||!active())return
   data=result
   render()
   scrollTo(0,0)
  }catch(e){if(loading.isConnected)loading.innerHTML=esc(e.message)+' <button onclick="ops.rules()">Retry</button>'}
 }
}
