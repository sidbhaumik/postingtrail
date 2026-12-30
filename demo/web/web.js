// Sends the app's /api/ requests to Python running in this page instead of a server.
(()=>{
 const waiting=new Map(),send=window.fetch.bind(window)
 let next=0
 const cover=document.createElement('div')
 cover.id='starting';cover.setAttribute('role','status')
 cover.innerHTML=`<style>
#starting{position:fixed;inset:0;z-index:99;display:grid;place-content:center;justify-items:center;gap:14px;padding:24px;background:#0b1a2b;color:#fff;text-align:center;font:17px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;transition:opacity .3s}
#starting h1{font-size:clamp(26px,6vw,40px);margin:0;color:#fff}#starting p{margin:0;color:#c7d3df;max-width:46ch}#starting small{color:#aebfce;font-size:15px}#starting a{color:#68ead6}
#starting i{width:220px;height:4px;border-radius:4px;background:#244357;overflow:hidden}#starting i:after{content:"";display:block;width:40%;height:100%;border-radius:4px;background:#68ead6;animation:slide 1.3s ease-in-out infinite alternate}
#starting.failed i,#starting.failed small{display:none}@keyframes slide{from{transform:translateX(0)}to{transform:translateX(150%)}}
@media(prefers-reduced-motion:reduce){#starting i:after{animation:none;width:100%}}</style>
<h1>Did the customer pay twice?</h1><p id="startingStep">Starting Python in your browser</p><i></i>
<p><small>The first visit takes a few seconds. Nothing is installed, and what you do stays on this page.</small></p>`
 document.body.append(cover)
 const step=text=>document.getElementById('startingStep').textContent=text
 function fail(reason){
  console.error('Demo failed to start:',reason)
  if(!cover.isConnected)document.body.append(cover)
  cover.classList.add('failed');cover.style.opacity=1
  document.getElementById('startingStep').innerHTML='The demo couldn’t start in this browser. <a href="">Try again</a> or <a href="../">watch the one-minute video</a>.'
  for(const done of waiting.values())done({status:503,result:{error:'The demo couldn’t start.'}})
  waiting.clear()
 }
 const worker=new Worker('worker.js',{type:'module'})
 worker.onerror=e=>fail(e.message||'worker')
 worker.onmessage=({data})=>{
  if(data.step)step(data.step)
  else if(data.failed)fail(data.failed)
  else if(data.ready)step('Loading the case')
  else{
   waiting.get(data.id)?.(data);waiting.delete(data.id)
   if(cover.isConnected&&!cover.classList.contains('failed')){cover.style.opacity=0;setTimeout(()=>cover.remove(),300)}
  }
 }
 window.fetch=(url,options={})=>{
  if(typeof url!=='string'||!url.startsWith('/api/'))return send(url,options)
  return new Promise(resolve=>{
   const id=++next
   waiting.set(id,({status,result})=>resolve(new Response(JSON.stringify(result),{status,headers:{'Content-Type':'application/json'}})))
   worker.postMessage({id,name:url.slice(5),body:options.body||'{}'})
  })
 }
})()
