// Queues failed POSTs in IndexedDB and replays them when back online.
(function(){
  const pills=[...document.querySelectorAll('#sync,#sync2')];
  const db=new Promise((res,rej)=>{const r=indexedDB.open('lounge',1);r.onupgradeneeded=()=>r.result.createObjectStore('q',{autoIncrement:true});r.onsuccess=()=>res(r.result);r.onerror=rej});
  const tx=async(m,f)=>{const d=await db;return new Promise(res=>{const s=d.transaction('q',m).objectStore('q');const r=f(s);r.onsuccess=()=>res(r.result)})};
  async function show(){const n=await tx('readonly',s=>s.count());pills.forEach(pill=>{
    pill.className='pill'+(navigator.onLine&&!n?'':' off');pill.textContent=navigator.onLine&&!n?'Online • Synced':(navigator.onLine?'Syncing • ':'Offline • ')+n+' Queued'})}
  async function flush(){if(!navigator.onLine)return;
    const d=await db;const keys=await tx('readonly',s=>s.getAllKeys()),vals=await tx('readonly',s=>s.getAll());
    for(let i=0;i<keys.length;i++){try{const r=await fetch(vals[i].url,{method:'POST',body:vals[i].body,headers:{'X-CSRFToken':vals[i].csrf}});if(r.ok||r.status<500)await tx('readwrite',s=>s.delete(keys[i]))}catch(e){break}}
    show();if(window.htmx&&document.getElementById('grid'))htmx.trigger('body','refresh')}
  document.addEventListener('htmx:sendError',async e=>{const c=e.detail.requestConfig;
    if(c.verb!=='post')return;await tx('readwrite',s=>s.add({url:c.path,body:new URLSearchParams(c.parameters).toString(),csrf:c.headers['X-CSRFToken']}));show()});
  window.addEventListener('online',flush);window.addEventListener('offline',show);show();flush();
  if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js');
})();
