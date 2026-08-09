(() => {
  async function refreshUnread() {
    try {
      const r = await fetch('/ui/event-attention', {credentials: 'same-origin', cache: 'no-store'});
      if (!r.ok) return;
      const data = await r.json();
      if (!data.available || typeof data.unread !== 'number') return;
      const badge = document.getElementById('nav-unread-badge');
      if (badge) {
        badge.textContent = data.unread > 99 ? '99+' : String(data.unread);
        badge.hidden = data.unread <= 0;
      }
      const overview = document.getElementById('overview-unread-count');
      if (overview) overview.textContent = String(data.unread);
      const eventsCount = document.getElementById('events-unread-count');
      if (eventsCount) eventsCount.textContent = String(data.unread);
    } catch (_) { /* Non verificabile non diventa guasto. */ }
  }

  async function autoMarkRead() {
    const form = document.querySelector('form[data-auto-mark-read="true"]');
    if (!form) return;
    const body = new FormData(form);
    try {
      const r = await fetch(form.action, {
        method: 'POST', body, credentials: 'same-origin', cache: 'no-store',
        headers: {'X-Requested-With': 'sentinel-web-panel'}
      });
      if (!r.ok) return;
      const data = await r.json();
      if (!data.ok) return;
      form.remove();
      const state = document.getElementById('event-read-state');
      if (state) {
        state.className = 'state compact state-up';
        state.textContent = 'Letto';
      }
      await refreshUnread();
    } catch (_) { /* Il pulsante resta disponibile se l'automazione fallisce. */ }
  }

  document.addEventListener('DOMContentLoaded', async () => {
    await refreshUnread();
    await autoMarkRead();
    window.setInterval(refreshUnread, 10000);
  });
})();
