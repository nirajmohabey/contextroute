const portfolio = 'https://portfolio-niraj-mohabeys-projects.vercel.app';

export function startPortfolioDemoMetrics(browser) {
  const {location, navigator, document} = browser;
  if (location.origin !== 'https://contextroute.vercel.app' ||
      navigator.doNotTrack === '1' || navigator.globalPrivacyControl) return;

  let clientId;
  try {
    const storage = browser.localStorage;
    if (storage.getItem('portfolio.analytics.excluded') === '1') return;
    clientId = storage.getItem('portfolio.demo.client');
    if (!/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(clientId)) {
      clientId = crypto.randomUUID();
      storage.setItem('portfolio.demo.client', clientId);
    }
  } catch { return; }

  // Keep the Google tag isolated from questions, results and the playground URL.
  const frame = document.createElement('iframe');
  frame.hidden = true;
  frame.title = 'Demo statistics';
  frame.referrerPolicy = 'no-referrer';
  frame.src = portfolio + '/demo-metrics.html';
  const pending = [];
  let ready = false;
  function send(message) {
    frame.contentWindow?.postMessage({channel:'portfolio-demo-v1', ...message}, portfolio);
  }
  frame.addEventListener('load', () => {
    send({type:'open', clientId, fromPortfolio:document.referrer.startsWith(portfolio + '/')});
    ready = true;
    for (const action of pending) send({type:'action', action});
    pending.length = 0;
  }, {once:true});
  document.body.appendChild(frame);

  return action => {
    if (!['playground','corpus','evaluation','run_query'].includes(action)) return;
    if (ready) send({type:'action', action});
    else if (pending.length < 20) pending.push(action);
  };
}
