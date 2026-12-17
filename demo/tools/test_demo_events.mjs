// Run with node --test demo/tools/test_demo_events.mjs (Node 22.7+).
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {startPortfolioDemoMetrics} from '../public/demo-events.js';

const portfolio = 'https://portfolio-niraj-mohabeys-projects.vercel.app';
const origin = 'https://contextroute.vercel.app';

test('the approved frame receives one open before any actions and no free text', () => {
  const frame = Object.assign(new EventTarget(), {style:{}});
  const messages = [];
  frame.contentWindow = {postMessage: (message, target) => {
    assert.equal(target, portfolio);
    messages.push(message);
  }};
  const stored = new Map();
  const record = startPortfolioDemoMetrics({
    location:{origin, pathname:'/'}, navigator:{}, sessionStorage:{getItem:()=>null},
    localStorage:{getItem:key=>stored.get(key), setItem:(key,value)=>stored.set(key,value)},
    document:{
      referrer:portfolio + '/?private',
      createElement:tag=>{assert.equal(tag, 'iframe'); return frame;},
      body:{appendChild:node=>assert.equal(node, frame)}
    }
  });
  assert.equal(frame.src, portfolio + '/demo-metrics.html');
  assert.equal(frame.height, '1');
  assert.match(frame.style.cssText, /visibility:hidden/);
  assert.equal(frame.referrerPolicy, 'no-referrer');
  const config = JSON.parse(readFileSync(new URL('../vercel.json', import.meta.url)));
  const policy = config.headers[0].headers.find(h=>h.key==='Content-Security-Policy');
  assert.ok(policy.value.split('; ').includes('frame-src ' + frame.src));

  record('corpus');
  record('private question');
  assert.equal(messages.length, 0);
  frame.dispatchEvent(new Event('load'));
  frame.dispatchEvent(new Event('load'));
  record('run_query');
  const channel = 'portfolio-demo-v1';
  const clientId = stored.get('portfolio.demo.client');
  assert.match(clientId, /^[a-f0-9-]{36}$/);
  assert.deepEqual(messages, [
    {channel, type:'open', clientId, path:'/', fromPortfolio:true, internal:false},
    {channel, type:'action', action:'corpus'},
    {channel, type:'action', action:'run_query'}
  ]);
});

test('report navigation uses a fixed path and accepts only report controls', () => {
  const messages = [];
  const frame = Object.assign(new EventTarget(), {style:{}});
  frame.contentWindow = {postMessage:message=>messages.push(message)};
  const record = startPortfolioDemoMetrics({
    location:{origin, pathname:'/retrieval', search:'?case=private'}, navigator:{},
    sessionStorage:{getItem:()=>null}, localStorage:{getItem:()=>null, setItem(){}},
    document:{referrer:origin+'/?q=private', createElement:()=>frame, body:{appendChild(){}}}
  });
  frame.dispatchEvent(new Event('load'));
  for (const action of ['run_query','change_engine','select_case','open_passage','private']) record(action);
  assert.equal(messages[0].path, '/retrieval');
  assert.equal(messages[0].internal, true);
  assert.equal(messages[0].fromPortfolio, false);
  assert.deepEqual(messages.slice(1).map(m=>m.action), ['change_engine','select_case','open_passage']);
  assert.doesNotMatch(JSON.stringify(messages), /private/);
});

test('previews and privacy preferences prevent tracking', () => {
  for (const overrides of [
    {location:{origin:'https://preview.example', pathname:'/'}},
    {location:{origin, pathname:'/unknown'}},
    {sessionStorage:{getItem:()=>'1'}},
    {navigator:{doNotTrack:'1'}},
    {navigator:{globalPrivacyControl:true}},
    {localStorage:{getItem:key=>key==='portfolio.analytics.excluded' ? '1' : null, setItem(){}}},
    {localStorage:{getItem:()=>{throw new Error('Storage blocked');}}}
  ]) {
    const browser = {location:{origin, pathname:'/'}, navigator:{}, sessionStorage:{getItem:()=>null}, localStorage:{getItem:()=>null, setItem(){}}, ...overrides};
    assert.equal(startPortfolioDemoMetrics(browser), undefined);
  }
});
