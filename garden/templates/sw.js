const version="xiaoqi-assets-v2.2.0";
const files=["site.css","install.js","app.js","experience.js","studio.js","studio.css","otter.png","workspace.js","icon-192.png","icon-512.png","icon-180.png","icon.svg","app.webmanifest","offline.html"].map(f=>"/static/"+f);
self.addEventListener("install",event=>event.waitUntil(
  caches.open(version).then(cache=>cache.addAll(files)).then(()=>self.skipWaiting())
));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
  for(const key of await caches.keys())
    if(key.startsWith("xiaoqi-assets-") && key!==version) await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
  const req=event.request,url=new URL(req.url);
  if(req.method!=="GET" || url.origin!==location.origin) return;
  if(req.mode==="navigate" && !url.pathname.startsWith("/api/")) {
    event.respondWith(fetch(req).catch(()=>caches.match("/static/offline.html")));
  } else if(files.includes(url.pathname) && !url.search) {
    event.respondWith(fetch(req).catch(()=>caches.match(req)));
  }
});
