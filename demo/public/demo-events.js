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
    frame.contentWindow?.postMessage({channel:'portfolio-demo-v1', ...message}, portfolio);
  }
  frame.addEventListener('load', () => {
    send({
      type:'open', clientId, path,
      fromPortfolio:document.referrer.startsWith(portfolio + '/'),
      internal:document.referrer.startsWith(location.origin + '/')
    });
    ready = true;
    for (const action of pending) send({type:'action', action});
    pending.length = 0;
  }, {once:true});
  document.body.appendChild(frame);

  const actions = path === '/retrieval'
    ? ['change_engine','select_case','open_passage']
    : ['playground','corpus','evaluation','run_query'];
  return action => {
    if (!actions.includes(action)) return;
    if (ready) send({type:'action', action});
    else if (pending.length < 20) pending.push(action);
  };
}
