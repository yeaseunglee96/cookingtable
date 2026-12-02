// S15P31E109-941: service worker of the web app (/app/). It does one thing: show the "분석이 끝났어요" Web Push and open the app when it
// is tapped. No fetch handler and no cache, so it never changes how pages or new builds load.
// iOS ends the subscription of a site that receives a push without showing a notice, so every push shows one.
self.addEventListener("install", () => { self.skipWaiting(); });
self.addEventListener("activate", (event) => { event.waitUntil(self.clients.claim()); });

self.addEventListener("push", (event) => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = {}; }
  const text = (v, fallback) => (typeof v === "string" && v.length > 0 && v.length <= 200 ? v : fallback);
  // only a page of this app may be opened from a notice
  const url = typeof data.url === "string" && /^\/app\/[A-Za-z0-9\-._~/?=&%]*$/.test(data.url) ? data.url : "/app/";
  const id = typeof data.request_id === "string" ? data.request_id.slice(0, 64) : "";
  event.waitUntil(self.registration.showNotification(text(data.title, "분석이 완료됐어요"), {
    body: text(data.body, "앱에서 결과를 확인해 주세요."),
    icon: "/app/apple-touch-icon.png",
    tag: id ? "analysis-" + id : "analysis",
    data: { url },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const path = (event.notification.data && event.notification.data.url) || "/app/";
  const target = new URL(path, self.location.origin).href;
  event.waitUntil((async () => {
    const open = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const c of open) {
      if (c.url.startsWith(self.location.origin + "/app/")) {
        await c.focus();
        if ("navigate" in c) { try { await c.navigate(target); } catch (e) { /* an uncontrolled page cannot be navigated; focusing is enough */ } }
        return;
      }
    }
    await self.clients.openWindow(target);
  })());
});
