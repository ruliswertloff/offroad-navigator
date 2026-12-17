/* Keeps the app itself (page, libraries, lettering) available with no network. Map areas are stored by the page. */
const V='app-1';
const F=['0-255','256-511','1280-1535','1536-1791','8192-8447','64256-64511','64512-64767','65024-65279'];
const SHELL=['./','manifest.webmanifest','lib/maplibre-gl.js','lib/maplibre-gl.css','lib/maplibre-contour.js','lib/mapbox-gl-rtl-text.min.js','lib/icon-180.png','lib/icon-192.png',
 ...['hebrew','latin'].flatMap(c=>[400,600,800].map(w=>`lib/assistant-${c}-${w}-normal.woff2`)),...['r','b'].flatMap(f=>F.map(x=>`fonts/${f}-${x}.pbf`))];
self.addEventListener('install',e=>e.waitUntil(caches.open(V).then(c=>c.addAll(SHELL.map(u=>new Request(u,{cache:'reload'})))).then(()=>self.skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n.startsWith('app-')&&n!==V).map(n=>caches.delete(n)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==location.origin||u.pathname.includes('/data/'))return;
 if(e.request.mode==='navigate')return e.respondWith((async()=>{const c=await caches.open(V);
  try{const r=await Promise.race([fetch(e.request),new Promise((_,no)=>setTimeout(no,4000))]);if(r.ok)c.put('./',r.clone());return r}catch{return await c.match('./')||fetch(e.request)}})());
 e.respondWith(caches.open(V).then(c=>c.match(e.request,{ignoreSearch:true})).then(r=>r||fetch(e.request)))});
