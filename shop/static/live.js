// A push is only a hint. Re-read the current, permission-checked view of the data.
(() => {
  const tools = document.querySelector('.live-tools');
  const state = tools.querySelector('.sync-state');
  const bell = tools.querySelector('.inbox');
  const count = bell.querySelector('.bell-count');
  const toast = document.querySelector('.live-toast');
  const form = bell.querySelector('form');
  const desk = tools.dataset.desk;
  const isBoard = !!document.querySelector('main.operations-desk');
  let content = bell.querySelector('.inbox-content');
  let stream, timer, toastTimer, busy = false, pending = false, stopped = false;
  let heartbeat = 0, request, paused = false;
  const url = isBoard ? desk + location.search : desk;

  function status(label, message) {
    state.hidden = false;
    state.textContent = label;
    state.title = message;
    state.dataset.connected = label === 'Live' ? 'yes' : 'no';
  }

  function announce(message, href) {
    const text = document.createElement(href ? 'a' : 'span');
    if (href) text.href = href;
    text.textContent = message;
    toast.replaceChildren(text);
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 6500);
  }

  function updateInbox(next) {
    const top = content.querySelector('.alert-scroll').scrollTop;
    const oldIds = new Set(Array.from(content.querySelectorAll('[data-id]'), el => el.dataset.id));
    const last = Math.max(0, ...oldIds);
    const arrivals = [...next.querySelectorAll('.unread')].filter(
      el => Number(el.dataset.id) > last && !oldIds.has(el.dataset.id)
    );
    if (arrivals.length) {
      const link = arrivals[0].querySelector('a');
      const summary = [...link.children].slice(0, 3).map(el => el.textContent).join(' · ');
      announce(summary + (arrivals.length > 1 ? ' (+' + (arrivals.length - 1) + ')' : ''), link.getAttribute('href'));
    }
    const focused = content.contains(document.activeElement);
    content.replaceWith(next);
    content = next;
    content.querySelector('.alert-scroll').scrollTop = top;
    count.textContent = content.dataset.unread;
    count.hidden = content.dataset.unread === '0';
    bell.querySelector('summary').setAttribute('aria-label', 'Team handoffs, ' + count.textContent + ' unread');
    if (focused) bell.querySelector('summary').focus({preventScroll:true});
  }

  function updateBoard(next) {
    const old = document.querySelector('main.operations-desk');
    const selected = old.querySelector('[data-segment][aria-current]')?.dataset.segment || '';
    const active = document.activeElement;
    const link = active.closest('a')?.getAttribute('href');
    const changed = new Map(Array.from(old.querySelectorAll('[data-job]'), row => [row.dataset.job, row.dataset.version]));
    for (const row of next.querySelectorAll('[data-job]')) {
      if (changed.get(row.dataset.job) !== row.dataset.version) row.classList.add('updated-job');
    }
    // Retain draft filters and warehouse entries, including selection and caret.
    // Moving a lead reorders the cards. Never copy one project's lane into another.
    const fields = 'input:not([type=hidden],dialog input),select:not([name=lane]),textarea';
    const lead = active.closest('.lanes article');
    const sameLead = lead && next.querySelector('#'+lead.id);
    if (sameLead && active.name === 'lane' &&
        lead.querySelector('[name=version]').value === sameLead.querySelector('[name=version]').value) {
      sameLead.querySelector('[name=lane]').value = active.value;
    }
    const previous = [...old.querySelectorAll(fields)];
    const updated = [...next.querySelectorAll(fields)];
    previous.forEach((el, i) => {
      const fresh = updated[i];
      if (!fresh || fresh.name !== el.name) return;
      if (el.tagName === 'SELECT' && ![...fresh.options].some(o => o.value === el.value)) {
        fresh.add(new Option(el.value, el.value));
      }
      fresh.value = el.value;
    });
    const open = [...old.querySelectorAll('details')].map(el => el.open);
    next.querySelectorAll('details').forEach((el, i) => { el.open = !!open[i]; });
    const focused = old.contains(active);
    const caret = previous.includes(active) ? active.selectionStart : null;
    const end = caret === null ? null : active.selectionEnd;
    const pos = old.querySelector('.scroll')?.scrollLeft;
    old.replaceWith(next);
    initBoard(selected);
    next.dispatchEvent(new Event('desk-updated', {bubbles:true}));
    next.querySelectorAll('[data-search]').forEach(el => {
      if (el.value) el.dispatchEvent(new Event('input'));
    });
    if (pos && next.querySelector('.scroll')) next.querySelector('.scroll').scrollLeft = pos;
    if (focused) {
      const match = (sameLead && active.name === 'lane' && sameLead.querySelector('[name=lane]')) ||
        updated[previous.indexOf(active)] ||
        (link && [...next.querySelectorAll('a')].find(el => el.getAttribute('href') === link)) ||
        (active.tagName === 'SUMMARY' && next.querySelector('summary'));
      if (match) {
        match.focus({preventScroll:true});
        if (caret !== null && match.setSelectionRange) match.setSelectionRange(caret, end);
      }
    }
  }

  function stop() {
    paused = true;
    clearTimeout(timer);
    request?.abort();
    if (stream) {
      stream.onmessage = stream.onerror = null;
      stream.close();
    }
    stream = null;
    heartbeat = 0;
  }

  function expired() {
    stopped = true;
    stop();
    status('Paused', 'Sign in again or check your access');
    bell.open = false;
    announce('Your access changed. Reopen the staff desk to continue.', '/staff/');
  }

  async function sync() {
    if (document.hidden || stopped || paused) return;
    if (document.querySelector('#reschedule[open]')) {
      clearTimeout(timer);
      timer = setTimeout(sync, 2000);
      return;
    }
    if (busy) { pending = true; return; }
    busy = true;
    const controller = new AbortController();
    request = controller;
    const timeout = setTimeout(() => controller.abort(), 18000);
    try {
      const headers = {'X-Desk-Revision': content.dataset.revision};
      if (!isBoard) headers['X-Desk-Inbox'] = 'only';
      const res = await fetch(url, {headers, cache:'no-store', signal:controller.signal});
      if (res.redirected || [401,403,404].includes(res.status)) return expired();
      if (!res.ok) throw Error();
      if (res.status !== 204) {
        if (document.querySelector('#reschedule[open]')) { pending=true; return; }
        // A template is inert while parsed, including images and form controls.
        const template = document.createElement('template');
        template.innerHTML = await res.text();
        const updated = template.content.querySelector('.inbox-content');
        if (!updated || updated.dataset.user !== content.dataset.user) return expired();
        if (isBoard) {
          const next = template.content.querySelector('main.operations-desk');
          if (!next) throw Error();
          const current = document.querySelector('main.operations-desk');
          if (next.dataset.work !== current.dataset.work) updateBoard(next);
        }
        updateInbox(updated);
      }
      const live = Date.now() - heartbeat < 26000;
      status(live ? 'Live' : 'Auto', live ? 'Connected to team updates' : 'Checking every 5 seconds');
    } catch {
      if (!paused) status('Retrying', 'Connection interrupted. Retrying automatically.');
    } finally {
      request = null;
      clearTimeout(timeout);
      busy = false;
      clearTimeout(timer);
      if (!document.hidden && !stopped && !paused) {
        timer = setTimeout(sync, pending ? 50 : state.textContent === 'Live' ? 30000 : 5000);
      }
      pending = false;
    }
  }

  function start() {
    if (document.hidden || stopped || stream) return;
    paused = false;
    clearTimeout(timer);
    if ('EventSource' in window) {
      stream = new EventSource(desk + 'stream/');
      stream.onmessage = event => {
        heartbeat = Date.now();
        if (event.data !== 'heartbeat') sync();
      };
      stream.onerror = () => {
        heartbeat = 0;
        // A navigation can interrupt the stream just before pagehide.
        clearTimeout(timer);
        timer = setTimeout(sync, 250);
      };
    }
    timer = setTimeout(sync, stream ? 1800 : 0);
  }
  form.addEventListener('click', async event => {
    const button = event.target.closest('[data-read]');
    if (!button || button.disabled) return;
    const data = new FormData(form);
    if (button.dataset.read) data.append('id', button.dataset.read);
    else content.querySelectorAll('.unread').forEach(row => data.append('id', row.dataset.id));
    button.disabled = true;
    try {
      const res = await fetch(form.action, {method:'POST', body:data});
      if (res.status !== 204) throw Error();
      sync();
    } catch {
      button.disabled = false;
      announce('Could not mark as read. Please try again.');
    }
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && bell.open) { bell.open = false; bell.querySelector('summary').focus(); }
  });
  document.addEventListener('click', e => { if (!bell.contains(e.target)) bell.open = false; });
  document.addEventListener('visibilitychange', () => document.hidden ? stop() : start());
  window.addEventListener('pagehide', stop);
  window.addEventListener('pageshow', e => { if (e.persisted) start(); });
  window.addEventListener('online', () => { stop(); start(); });
  start();
})();
