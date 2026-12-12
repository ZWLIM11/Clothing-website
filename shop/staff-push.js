// Push only. No fetch handler or offline storage of private staff pages.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

self.addEventListener('push', event => {
  let data = {};
  try { data = event.data.json() || {}; } catch { /* Always show a visible fallback. */ }
  const options = {
    body: data.body || 'Open your staff inbox for updates.',
    icon: '/static/operations-192.png',
    data: {handoff: data.handoff, seller: data.seller},
  };
  if (data.handoff) options.tag = 'handoff-' + data.handoff;
  if (data.quiet === true) options.silent = true;
  event.waitUntil(self.registration.showNotification(data.title || 'CM Operations', options));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const {handoff, seller} = event.notification.data || {};
  let path = '/staff/';
  if (/^[1-9]\d{0,18}$/.test(handoff)) path += 'alert/' + handoff + '/';
  else if (seller === 'cy' || seller === 'mg') path += seller + '/notifications/';
  event.waitUntil(self.clients.openWindow(new URL(path, self.location.origin).href));
});
