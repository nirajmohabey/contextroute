const portfolio = 'https://portfolio-niraj-mohabeys-projects.vercel.app';

export function startPortfolioDemoMetrics(browser, initialHash = browser.location.hash) {
  const {location, navigator, document} = browser;
  const path = location.pathname === '/retrieval.html' ? '/retrieval' : location.pathname;
  if (location.origin !== 'https://contextroute.vercel.app' ||
      (path !== '/' && path !== '/retrieval') ||
      navigator.doNotTrack === '1' || navigator.globalPrivacyControl) return;

  let clientId;
  try {
    // The portfolio's storage can be partitioned inside the measurement frame.
    const excluded = 'portfolio.analytics.excluded';
    if (initialHash === '#analytics-excluded') {
      browser.sessionStorage.setItem(excluded, '1');
      return;
    }
    const storage = browser.localStorage;
    if (storage.getItem(excluded) === '1' || browser.sessionStorage.getItem(excluded) === '1') return;
    clientId = storage.getItem('portfolio.demo.client');
    if (!/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(clientId)) {
      clientId = crypto.randomUUID();
      storage.setItem('portfolio.demo.client', clientId);
    }
  } catch { return; }

  // Read only the two approved test campaigns after the existing privacy checks.
  // A malformed tag is ordinary traffic, never an opt-out or a way around one.
  function qaCampaign() {
    const query = new URLSearchParams(location.search || "");
    const sources = query.getAll("utm_source");
    const media = query.getAll("utm_medium");
    const explicit = sources.length === 1 && media.length === 1 && media[0] === "test"
      && (sources[0] === "portfolio_qa" || sources[0] === "context_route_qa");
    let source = explicit ? sources[0] : null;
    try {
      const key = "portfolio.demo.qa";
      const previous = browser.sessionStorage.getItem(key);
      const internal = document.referrer.startsWith(location.origin + "/");
      if (source) browser.sessionStorage.setItem(key, source);
      else if (previous === "portfolio_qa" || previous === "context_route_qa") {
        if (internal && !sources.length && !media.length) source = previous;
        else browser.sessionStorage.removeItem(key);
      }
    } catch { /* Keep an explicit test marker even if temporary storage is full. */ }
    return source ? { qaSource: source, qaMedium: "test" } : {};
  }
  function externalReferral() {
    const ref = document.referrer;
    if (!ref || ref.startsWith(portfolio + "/") || ref.startsWith(location.origin + "/")) return {};
    // A Google referrer is not proof of organic search. Keep no URL or query.
    const google = /^https:\/\/(?:www\.)?google\.(?:com|co\.uk|ca|co\.in|com\.au|de|fr|in)\//i.test(ref);
    return { externalReferrer: google ? "google" : "other" };
  }
  // Stop for the lifetime of this frame if a privacy preference changes.
  let disabled = false;
  function maySend() {
    if (disabled || frame.isConnected === false) return false;
    try {
      const excluded = "portfolio.analytics.excluded";
      if (location.hash === "#analytics-excluded") browser.sessionStorage.setItem(excluded, "1");
      if (navigator.doNotTrack !== "1" &&
          !("globalPrivacyControl" in navigator && navigator.globalPrivacyControl === true) &&
          browser.sessionStorage.getItem(excluded) !== "1" &&
          browser.localStorage.getItem(excluded) !== "1") return true;
    } catch { /* Treat newly blocked app storage as an exclusion. */ }
    disabled = true;
    frame.remove();
    return false;
  }

  // Only the visible, focused top document can report active time.
  function startDemoClock() {
    const view = document.defaultView;
    if (!view || !frame.isConnected || view.top !== view) return () => {};
    const clock = () => view.performance.now();
    let suspended = false;
    const focused = () => !suspended && document.visibilityState === "visible" && document.hasFocus();
    let foreground = focused();
    let previous = clock();
    let idleAt = previous + 60000;
    let elapsed = 0;
    function accrue() {
      const now = clock();
      if (foreground) elapsed += Math.max(0, Math.min(idleAt, now) - previous);
      previous = now;
    }
    const stop = () => {
      view.clearInterval(timer);
      controller.abort();
    };
    function flush() {
      if (!maySend()) return stop();
      accrue();
      const seconds = Math.min(60, Math.floor(elapsed / 1000));
      if (seconds > 0) {
        elapsed -= seconds * 1000;
        frame.contentWindow?.postMessage({ channel: "portfolio-demo-v1", type: "active", seconds }, portfolio);
      }
    }
    function pause() {
      flush();
      foreground = false;
    }
    function transition() {
      flush();
      const next = focused();
      if (next && !foreground) idleAt = previous + 60000;
      foreground = next;
    }
    function interact(event) {
      if (!event.isTrusted || !focused()) return;
      accrue();
      foreground = true;
      idleAt = previous + 60000;
    }
    const controller = new AbortController();
    const options = { signal: controller.signal, passive: true, capture: true };
    for (const name of ["pointerdown", "keydown", "wheel", "touchmove"]) {
      document.addEventListener(name, interact, options);
    }
    document.addEventListener("visibilitychange", transition, options);
    view.addEventListener("focus", transition, { signal: controller.signal });
    view.addEventListener("blur", pause, { signal: controller.signal });
    view.addEventListener("pagehide", () => { suspended = true; pause(); }, options);
    view.addEventListener("pageshow", () => { suspended = false; transition(); }, options);
    const timer = view.setInterval(flush, 20000);
    return () => {
      flush();
      stop();
    };
  }
  // Keep the Google tag isolated from questions, results and the playground URL.
  const frame = document.createElement('iframe');
  // A zero-height viewport can trigger an automatic scroll event at load time.
  frame.width = frame.height = '1';
  frame.style.cssText = 'position:fixed;top:0;left:0;border:0;visibility:hidden;pointer-events:none';
  frame.tabIndex = -1;
  frame.ariaHidden = 'true';
  frame.title = 'Demo statistics';
  frame.referrerPolicy = 'no-referrer';
  frame.src = portfolio + '/demo-metrics.html';
  const pending = [];
  let ready = false;
  function send(message) {
    if (!maySend()) return;
    frame.contentWindow?.postMessage({channel:'portfolio-demo-v1', ...message}, portfolio);
  }
  frame.addEventListener('load', () => {
    if (!maySend()) return;
    send({
      type:'open', clientId, path,
      ...qaCampaign(), ...externalReferral(), fromPortfolio:document.referrer.startsWith(portfolio + '/'),
      internal:document.referrer.startsWith(location.origin + '/')
    });
    ready = true;
    startDemoClock();
    for (const action of pending) send({type:'action', action});
    pending.length = 0;
  }, {once:true});
  document.body.appendChild(frame);

  const actions = path === '/retrieval'
    ? ['change_engine','select_case','open_passage']
    : ['playground','corpus','evaluation','run_query'];
  // Only fixed GitHub links belonging to this project are eligible.
  if (document.defaultView) document.addEventListener("click", event => {
    if (!event.isTrusted || !(event.target instanceof Element)) return;
    const link = event.target.closest("a[href]");
    if (!link || link.origin !== "https://github.com" ||
        !/^\/nirajmohabey\/contextroute(?:\/|$)/.test(link.pathname)) return;
    const action = "github_link";
    if (ready) send({type:"action", action});
    else if (pending.length < 20) pending.push(action);
  }, true);
  return action => {
    if (!actions.includes(action)) return;
    if (ready) send({type:'action', action});
    else if (pending.length < 20) pending.push(action);
  };
}
