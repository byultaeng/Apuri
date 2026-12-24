/* Fluentia (EN·JP) 공부 서비스 워커
 * - HTML: 네트워크 우선(매일 오전 6시 새 Day가 바로 반영되도록), 실패 시 캐시 fallback
 * - 오디오/아이콘 등 정적 파일: 캐시 우선(한 번 받으면 오프라인에서도 재생)
 * - 공개 웹앱은 /Apuri/ 허브와 /Apuri/en/, /Apuri/jp/ 두 앱만 둔다(/kr/ 제거).
 * 캐시 버전은 배포 시 필요하면 바꿔도 되고, HTML 은 항상 네트워크를 먼저 본다.
 */
const CACHE_NAME = 'lang-study-v100';
const CORE_ASSETS = ['./', './manifest.json', './icons/icon-192.png', './icons/icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // 버전 확인 파일(version.json)은 절대 캐시하지 않고 항상 네트워크에서 새로 받는다.
  if (url.pathname.endsWith('/version.json') || url.pathname.endsWith('/notices.json')) {
    event.respondWith(
      fetch(req, { cache: 'no-store' }).catch(function () {
        return new Response('{"version":""}', {
          status: 503,
          headers: { 'Content-Type': 'application/json' },
        });
      })
    );
    return;
  }

  const isHtml = req.mode === 'navigate' || url.pathname.endsWith('/') || url.pathname.endsWith('.html');
  if (isHtml) {
    // 네트워크 우선: 최신 index.html(새 Day)을 바로 받아온다.
    event.respondWith(
      fetch(req, { cache: 'no-cache' })
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => caches.match(req).then((cached) => cached || caches.match('./')))
    );
    return;
  }

  // 뱅크 데이터(fluentia_*_banks.json)는 네트워크 우선: 최신 검수 데이터를 바로 쓰고,
  // 받은 사본은 오프라인 대비로만 캐시에 둔다(캐시 우선이면 예전 뱅크가 남는다).
  if (url.pathname.endsWith('_banks.json')) {
    event.respondWith(
      fetch(req, { cache: 'no-cache' })
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => caches.match(req).then((cached) => cached || Response.error()))
    );
    return;
  }

  // 정적 파일(audio, icons, manifest): 캐시 우선 + 백그라운드 갱신
  event.respondWith(
    caches.match(req).then((cached) => {
      const network = fetch(req, { cache: 'no-cache' })
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => cached);
      return cached || network;
    })
  );
});
