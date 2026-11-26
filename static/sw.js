// Özel (giriş gerektiren) sayfalar önbelleğe alınmaz; yalnızca tasarım dosyaları saklanır.
const C = 'rota-v1';
const offline = () => new Response('<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body style="font-family:sans-serif;padding:28px;background:#f4f7fb;color:#14213d"><h2>İnternet bağlantısı yok</h2><p>ROTA verilerine ulaşmak için internete bağlı olmalısın. Bağlanınca sayfayı yenile.</p>', {headers: {'content-type': 'text/html; charset=utf-8'}});
self.addEventListener('install', e => { e.waitUntil(caches.open(C).then(c => c.addAll(['/static/style.css', '/static/icon.svg']))); self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== C).map(x => caches.delete(x))))); self.clients.claim(); });
self.addEventListener('fetch', e => {
  if (e.request.method !== 'GET') return;
  const u = new URL(e.request.url), st = u.pathname.startsWith('/static/');
  e.respondWith(fetch(e.request).then(r => { if (st && r.ok) { const cp = r.clone(); caches.open(C).then(c => c.put(e.request, cp)); } return r; })
    .catch(() => caches.match(e.request).then(r => r || offline())));
});
