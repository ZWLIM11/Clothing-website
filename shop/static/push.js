(() => {
  const page = document.querySelector('.push-settings');
  const get = id => document.getElementById(id);
  const feedback = get('device-feedback');
  const enable = get('enable-push'), test = get('test-push'), disable = get('disable-push');
  const count = document.querySelector('.connected-count');
  const state = get('device-state');
  const apple = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const standalone = navigator.standalone || matchMedia('(display-mode: standalone)').matches;
  let registration, subscription;

  page.querySelector('.push-form').addEventListener('input', event => {
    event.target.closest('label')?.classList.add('modified');
    get('save-feedback').textContent = 'Unsaved changes';
  });

  function display(label, message, connected = false, available = true) {
    state.textContent = label;
    state.classList.toggle('connected', connected);
    feedback.textContent = message;
    enable.hidden = !available || connected;
    test.hidden = disable.hidden = !connected;
  }

  async function send(action) {
    const response = await fetch(location.pathname + 'device/', {
      method: 'POST', cache: 'no-store',
      headers: {'Content-Type': 'application/json',
        'X-CSRFToken': page.querySelector('[name=csrfmiddlewaretoken]').value},
      body: JSON.stringify({action, subscription, account: page.dataset.account, key: page.dataset.key}),
    });
    if (response.redirected || !response.headers.get('content-type')?.includes('application/json')) {
      throw Error('Reopen the staff desk and sign in again.');
    }
    const result = await response.json();
    if (response.status === 410) {
      await subscription.unsubscribe().catch(() => {});
      subscription = null;
      display('Off', '');
    }
    if (!response.ok) throw Error(result.error);
    if (count && result.count !== undefined) count.textContent = result.count;
    return result;
  }

  function applicationKey() {
    const raw = page.dataset.key.replace(/-/g, '+').replace(/_/g, '/');
    return Uint8Array.from(atob(raw + '='), char => char.charCodeAt(0));
  }

  function denied() {
    display('Blocked', 'Allow notifications for CM Operations in device or browser settings, then reopen this page.', false, false);
  }

  async function init() {
    if (apple && !standalone) {
      get('apple-help').open = true;
      return display('Set up needed', 'Use the Home Screen app to enable iPhone and iPad alerts.', false, false);
    }
    if (!window.isSecureContext || !('serviceWorker' in navigator) ||
        !('PushManager' in window) || !('Notification' in window)) {
      return display('Unavailable', 'Use a supported browser over HTTPS. You can still use the staff inbox.', false, false);
    }
    if (Notification.permission === 'denied') return denied();
    display('Checking', 'Checking this device…', false, false);
    try {
      await navigator.serviceWorker.register('/staff-push.js', {scope:'/', updateViaCache:'none'});
      registration = await navigator.serviceWorker.ready;
      subscription = await registration.pushManager.getSubscription();
      if (subscription && (await send('status')).enabled) {
        const current = new Uint8Array(subscription.options?.applicationServerKey);
        if (!current.length || applicationKey().every((byte, i) => byte === current[i])) {
          return display('Connected', 'Send a test to check your sound and lock screen.', true);
        }
        return display('Reconnect', 'The notification key changed. Enable again on this device.');
      }
      display('Off on this device', 'Connect your departments across both sellers.');
    } catch (error) {
      display('Unable to connect', 'Check your connection and reopen notification settings.', false, false);
    }
  }

  async function busy(task) {
    const buttons = [enable, test, disable];
    buttons.forEach(button => button.disabled = true);
    try {
      await task();
    } catch (error) {
      if (Notification.permission === 'denied') denied();
      else feedback.textContent = error.name === 'Error' ? error.message : 'Could not finish. Check permissions and try again.';
    } finally {
      buttons.forEach(button => button.disabled = false);
    }
  }

  enable.addEventListener('click', () => busy(async () => {
    // Request permission inside the tap, before any network request (required on iOS).
    const permission = Notification.permission === 'granted' ? 'granted' : await Notification.requestPermission();
    if (permission === 'denied') return denied();
    if (permission !== 'granted') return display('Off', 'Tap Enable notifications when you’re ready.');
    feedback.textContent = 'Connecting this device…';
    if (subscription) await subscription.unsubscribe();
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true, applicationServerKey: applicationKey(),
    });
    await send('enable');
    display('Connected', 'Ready. Send a test to check your sound and lock screen.', true);
  }));

  disable.addEventListener('click', () => busy(async () => {
    await send('disable');
    await subscription.unsubscribe().catch(() => {});
    subscription = null;
    display('Off on this device', 'Your department settings are saved.');
  }));

  test.addEventListener('click', () => busy(async () => {
    feedback.textContent = 'Sending a test alert…';
    await send('test');
    feedback.textContent = 'Test accepted by the push service. Check your notifications and sound settings.';
  }));

  init();
})();
