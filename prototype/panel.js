function policyPanel(x) {
  const [id,title] = policies[x.status]
  return `<div class="box">
    <section><h2>Investigation context</h2>${tag('Synthetic records')}</section>
    <div class="row" style="gap:32px">
      <div><small>Customer · Account</small><br>${esc(x.display_alias)} · AC-${x.account_id}</div>
      <div><small>Transaction · Currency</small><br>Card purchase · USD</div>
      <div><small>Merchant · Reference</small><br>${x.merchant} · M-${x.merchant_id}</div>
    </div>
    <hr style="border:0;border-top:1px solid #dee5ed;margin:18px 0">
    <section><b>Company policies · Sample library</b>
      <input type="search" placeholder="Search policies or ID" aria-label="Search policies" oninput="filterPolicies(this)">
    </section>
    <p>Suggested for ${reasons[x.status]} · ${id} · ${title}</p>
    <div>${[x.status,...policies.map((_,i)=>i).filter(i=>i!==x.status)].map((i,k)=>{
      const [code,name,body,version,effective]=policies[i]
      return `<details data-policy ${k?'hidden':'open'}><summary>${code} · ${name}</summary>
        <small>Meridian Bank · ${version} · Effective ${effective}</small><p>${body}</p></details>`
    }).join('')}</div>
    <small data-empty hidden>No matching policy. Clear the search to return to the suggested procedure.</small>
    <button onclick="this.parentElement.querySelector('input').value='';filterPolicies(this.parentElement.querySelector('input'),true)">Browse all policies</button>
  </div>`
}

function filterPolicies(input, all=false) {
  const panel=input.closest('.box')
  const term=input.value.trim().toLowerCase()
  let count=0
  panel.querySelectorAll('[data-policy]').forEach((item,i)=>{
    item.hidden=term?!item.textContent.toLowerCase().includes(term):!all && i!==0
    item.open=!item.hidden && (!!term || i===0)
    if(!item.hidden) count++
  })
  panel.querySelector('[data-empty]').hidden=count>0
}
