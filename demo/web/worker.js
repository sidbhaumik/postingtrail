// Runs the demo's Python away from the page, so the page stays responsive.
import {loadPyodide} from 'https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs'
let reply
const ready=(async()=>{
 const app=fetch('app.zip').then(r=>{if(!r.ok)throw Error('app.zip: '+r.status);return r.arrayBuffer()})
 app.catch(()=>{})
 const python=await loadPyodide()
 postMessage({step:'Opening the saved data'})
 python.unpackArchive(await app,'zip',{extractDir:'/app'})
 python.runPython("import sys; sys.path[:0]=['/app/demo','/app/demo/web']; import browser")
 reply=python.pyimport('browser').reply
 postMessage({ready:true})
})()
ready.catch(e=>postMessage({failed:String(e)}))
onmessage=async({data:{id,name,body}})=>{
 try{await ready;const [status,result]=JSON.parse(reply(name,body));postMessage({id,status,result})}
 catch(e){console.error(e);postMessage({id,status:500,result:{error:'The demo stopped. Reload the page to start again.'}})}
}
