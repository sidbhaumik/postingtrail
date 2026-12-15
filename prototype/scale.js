const scaleDesk=(()=>{
 let current,request=0
 const number=x=>x.toLocaleString('en-US')
 const seconds=x=>x.toFixed(2)+' s'
 function day(i){
  const d=current.days[i]
  document.getElementById('daily').innerHTML=`<b>${esc(d.business_date)}</b> · ${d.missing} missing postings · ${number(d.matched)} of ${number(d.groups_n)} groups matched · ${money(d.cleared)} cleared · ${money(d.posted)} posted`
 }
 async function open(){
  const seq=++request
  view.innerHTML='<h1>Data platform</h1><p role=status>Reading 90-day Delta aggregates…</p>'
  try{
   const res=await fetch('/api/scale',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
   if(!res.ok)throw Error()
   const d=await res.json()
   if(page!==11||seq!==request)return
   current=d
   const max=Math.max(1,...d.days.map(t=>t.missing))
   const start=d.days[0].business_date,end=d.days.at(-1).business_date
   view.innerHTML=`<section><div><h1>Data platform</h1><p>Scale replay · ${esc(start)} to ${esc(end)} · Synthetic USD</p></div><button onclick="scaleDesk.open()">Refresh</button></section>
   <div class=stats>${[['Business days',d.days.length],['Reference groups',d.groups],['Open groups',d.groups-d.matched],['Quarantined events',d.rejected_count]].map(([k,v])=>`<div class=box><small>${k}</small><b>${number(v)}</b></div>`).join('')}</div>
   <div class=box><h2>Missing postings by day</h2><p>Peak · ${max} missing postings. Select a bar to inspect the daily totals.</p>
   <div style="display:flex;align-items:end;gap:2px;height:110px;overflow:auto">${d.days.map((t,i)=>`<button style="flex:1;min-width:4px;padding:0;border:0;background:${t.missing>1?'#b75a15':'#118377'};height:${100*t.missing/max}%" aria-label="${t.business_date} · ${t.missing} missing" onclick="scaleDesk.day(${i})"></button>`).join('')}</div>
   <section><small>${start}</small><small>${end}</small></section><p id=daily></p></div>
   <div class=box><h2>Verified processing phases</h2>
   <small>Latest 15 completed phases · Wall time excludes compute startup · Replays overlap and must not be summed</small>
   <table><tr><th>Run / phase</th><th>Input events</th><th>Ingest</th><th>Quality</th><th>Matching</th><th>Total incl. checks</th><th>Events/s</th></tr>
   ${d.runs.map(r=>`<tr><td>${esc(r.job_run)} · ${esc(r.phase)}</td><td>${number(r.events)}</td><td>${seconds(r.ingest_seconds)}</td><td>${seconds(r.quality_seconds)}</td><td>${seconds(r.match_seconds)}</td><td>${seconds(r.elapsed_seconds)}</td><td>${number(Math.round(r.events/r.elapsed_seconds))}</td></tr>`).join('')}</table></div>
   <div class=grid><div class=box><h2>Distributed matching</h2><table><tr><th>Outcome</th><th>Groups</th><th>Clearing</th></tr>${d.outcomes.map(o=>`<tr><td>${esc(o.outcome)}</td><td>${number(o.records)}</td><td>${money(o.cents)}</td></tr>`).join('')}</table></div>
   <div class=box><h2>Quarantine</h2>${d.rejected.map(q=>`<p>${tag(q.rejection,'warn')} · ${q.records} events</p><small>${q.first_day} to ${q.last_day}</small>`).join('')||'No rejected events'}
   <p>Rejected events remain in Bronze and quarantine. This benchmark is separate from the operational case queue.</p></div></div>`
   day(d.days.findIndex(x=>x.missing===max))
  }catch{
   if(page===11&&seq===request)view.innerHTML='<h2>Scale metrics unavailable</h2><p>Check the Lakeflow run and SQL warehouse access.</p><button onclick="scaleDesk.open()">Retry</button>'
  }
 }
 return {open,day}
})()
