import './schematic.js';
import {showReference,snapshot} from './reference.js';

// A blocked analytics script must not prevent search or navigation.
const initialHash = location.hash;
const metrics = import('./demo-events.js')
  .then(({startPortfolioDemoMetrics}) => startPortfolioDemoMetrics(window, initialHash))
  .catch(() => undefined);
function recordAction(action) {
  metrics.then(record => record?.(action));
}

const $ = id => document.getElementById(id);
const names = {documentation:'Documentation', forums:'Forum', blogs:'Engineering blog'};
const prettyFileNames = {
  'api_reference.md':'API reference', 'hipaa_compliance.md':'HIPAA compliance', 'user_guide.md':'User guide',
  'ai_improvements_2024.md':'AI improvements in 2024', 'ehr_integration_guide.md':'EHR integration guide',
  'security_best_practices.md':'Security best practices', 'coding_suggestions_workflow.json':'Coding suggestions workflow',
  'epic_integration_issues.json':'Epic integration issues', 'voice_recognition_accuracy.json':'Voice recognition accuracy'
};
const dots = {documentation:'doc',forums:'forum',blogs:'blog'};
const strategies = {weighted:'Weighted hybrid', rrf:'Reciprocal rank fusion', lexical:'BM25 keyword search'};
function el(tag, className, content) {
  const node = document.createElement(tag);
  if(className) node.className = className;
  if(content != null) node.textContent = content;
  return node;
}
const number = n => typeof n === 'number' && Number.isFinite(n) ? n.toFixed(3) : '—';

function excerpt(text) {
  const quote = el('blockquote');
  let inCode = false;
  for(const line of text.split('\n')) {
    if(line.trimStart().startsWith('```')) {inCode = !inCode;continue;}
    const row=el('div','excerpt-line');
    if(inCode) row.append(el('code','',line));
    else if(/^\[Section: .*\]$/.test(line)) continue;
    else {
      const heading=line.match(/^#{1,6}\s+(.+)/);
      const content=heading ? heading[1] : line.replace(/^\s*[-*]\s+/,'• ');
      if(heading) row.classList.add('excerpt-heading');
      for(const part of content.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)) {
        if(part.startsWith('**') && part.endsWith('**') && part.length>4) row.append(el('strong','',part.slice(2,-2)));
        else if(part.startsWith('`') && part.endsWith('`') && part.length>2) row.append(el('code','',part.slice(1,-1)));
        else row.append(document.createTextNode(part));
      }
    }
    quote.append(row);
  }
  return quote;
}

function passage(item,index,strategy,version) {
  const details = el('details','passage');
  details.id = 'passage-' + (index + 1);
  details.open = index === 0;
  const summary = el('summary');
  const plus = el('span','expand','+');
  plus.setAttribute('aria-hidden','true');
  summary.append(el('span','rank',String(index+1).padStart(2,'0')),el('span','source-dot '+(dots[item.type]||'')),
    el('span','passage-title',prettyFileNames[item.file] || item.file),el('span','type',names[item.type] || item.type),el('span','score','Score '+number(item.score)),plus);
  const body = el('div','detail-body');
  body.append(excerpt(item.text));
  const scores = el('div','score-list');
  const ranks = el('p','component-ranks', strategy === 'lexical' ? 'Keyword rank ' + (index + 1) :
    'Dense rank ' + (item.dense_rank ?? '—') + ' · Lexical rank ' + (item.lexical_rank ?? 'no match'));
  body.append(ranks);
  if(strategy === 'lexical') {
    scores.append(el('span','','BM25 score ' + number(item.bm25_raw)));
  } else if(strategy === 'rrf') {
    if(Number.isFinite(item.rrf_raw)) scores.append(el('span','','Raw RRF ' + item.rrf_raw.toFixed(5)));
    scores.append(el('span','','Scaled fusion ' + number(item.fusion_score)));
  } else {
    scores.append(el('span','','Dense ' + number(item.dense)),el('span','','BM25 ' + number(item.bm25)),
      el('span','','Weighted blend ' + number(item.fusion_score)));
  }
  if (strategy !== 'lexical') scores.append(el('span','','Intent boost ' + number(item.boost)));
  body.append(scores);
  if (version && item.chunk_id) {
    const citation = el('a','source-file','Open cited passage · ' + item.chunk_id);
    citation.href='/api/query?' + new URLSearchParams({chunk_id:item.chunk_id,corpus_version:version});
    body.append(citation);
  }
  if(Object.hasOwn(names,item.type) && Object.hasOwn(prettyFileNames,item.file)){
    const link = el('a','source-file','Read '+item.file+' on GitHub');
    link.href=snapshot+'data/'+item.type+'/'+encodeURIComponent(item.file);
    body.append(link);
  }
  details.append(summary,body);
  return details;
}

function showAnswer(data, passages) {
  const content = $('answer-body');
  const answer = data.answer;
  const index = answer?.citation_id ? data.results.findIndex(hit =>
    hit.chunk_id === answer.citation_id && hit.file === answer.file && hit.type === answer.type) : -1;
  content.replaceChildren();
  if(index < 0 || !answer.text?.trim()) {
    const message = data.results.length
      ? 'The cross-encoder found insufficient support to quote an answer from the retrieved passages.'
      : 'No supporting passage was found in the source corpus.';
    content.append(el('p','answer-abstain',message));
  } else {
    const evidence = passages[index];
    const citation = el('button','answer-citation','View passage ' + (index + 1) + ' · ' + (prettyFileNames[answer.file] || answer.file));
    citation.type = 'button';
    citation.setAttribute('aria-controls',evidence.id);
    citation.addEventListener('click',() => {
      evidence.open = true;
      evidence.querySelector('summary').focus({preventScroll:true});
      evidence.scrollIntoView({block:'nearest'});
    });
    content.append(el('p','quote-label','Source quotation selected by the cross-encoder'),excerpt(answer.text),citation);
  }
  $('answer').hidden = false;
}

let managedReport;
async function linkManagedComparison(container, query, version) {
  try {
    managedReport ??= fetch('/databricks-sql-retrieval.json').then(response => {
      if (!response.ok) throw new Error('No managed run');
      return response.json();
    });
    const report = await managedReport;
    if (report.corpus_version !== version) return;
    const sample = report.queries.find(entry => entry.query.toLowerCase() === query.toLowerCase());
    if (sample) {
      const link = el('a','source-file','Compare the Databricks results for this question');
      link.href = '/retrieval?' + new URLSearchParams({case:sample.id});
      container.append(link);
    }
  } catch { managedReport = undefined; }
}

function showResults(query,data) {
  const body=$('result-body');
  const trace=el('div','trace');
  trace.append(el('p','last-query',query));
  const route = el('p','','Intent ');
  route.append(el('strong','',data.intent.toLowerCase()));
  const mode = el('p','','Retrieval ');
  const strategy = data.strategy || 'weighted';
  mode.append(el('strong','',strategies[strategy]));
  trace.append(route,mode);
  const duration = el('p','','Search time ');
  duration.append(el('strong','',Math.round(data.elapsed_ms)+' ms'));
  trace.append(duration);
  body.replaceChildren(trace);
  void linkManagedComparison(trace,query,data.corpus_version);
  const passages = data.results.map((item,index) => passage(item,index,strategy,data.corpus_version));
  showAnswer(data,passages);
  $('result-meta').textContent = data.results.length+' passages';
  if(data.results.length) {
    body.append(...passages);
    const explanation = strategy === 'lexical' ? 'BM25 ranks passages by their matching terms. The answer selector then checks whether a retrieved passage supports a quotation.' : strategy === 'rrf'
      ? 'Reciprocal rank fusion adds 1 / (60 + rank) from dense retrieval and from BM25 when a keyword matches. The sum is scaled by 30.5 before adding the intent boost.'
      : 'Weighted hybrid combines 65% dense similarity with 35% BM25 keyword relevance, then adds a source boost based on the question’s intent.';
    body.append(el('p','score-note',explanation));
  } else {
    body.append(el('p','result-empty','No relevant passages found. Try a question about the API, Epic integration, or voice recognition.'));
  }
  $('status').textContent='Search complete. '+data.results.length+' passages for '+query;
}
let pending;
async function search() {
  const input=$('question');
  const query=input.value.trim();
  const strategy=$('strategy').value;
  if(!query || !/[\p{L}\p{N}]/u.test(query)) {
    input.setCustomValidity('Enter a question containing a letter or number.');
    input.reportValidity(); return;
  }
  recordAction('run_query');
  pending?.abort();
  const request = new AbortController();
  pending = request;
  const run=$('run');
  let timedOut=false;
  const timer=setTimeout(()=>{timedOut=true;request.abort();},55000);
  run.disabled=true; run.lastElementChild.textContent='Searching…'; $('error').hidden=true;
  $('answer').hidden=true;
  $('result-meta').textContent='';
  $('result-body').replaceChildren(el('p','result-empty','Searching the source corpus…'));
  $('results').setAttribute('aria-busy','true'); $('status').textContent='Searching the corpus.';
  try {
    const res=await fetch('/api/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query,strategy}),signal:request.signal});
    if(!res.ok) throw new Error('Search returned '+res.status);
    const data=await res.json();
    if(pending!==request) return;
    showResults(query,data);
    if(!$('playground').hidden) {
      $('answer-title').focus({preventScroll:true});
      $('answer').scrollIntoView({block:'nearest'});
    }
  } catch(e) {
    if(pending!==request || (e.name==='AbortError' && !timedOut)) return;
    $('error').hidden=false;
    $('error').textContent=timedOut?'The search took longer than expected. Run the query again.':'Search is temporarily unavailable. Run the query again to retry.';
    $('result-body').replaceChildren(el('p','result-empty','No results to display for this request.'));
    $('status').textContent='Search failed.';
  } finally {
    clearTimeout(timer);
    if(pending===request) {
      pending=null;run.disabled=false;run.lastElementChild.textContent='Run query';$('results').removeAttribute('aria-busy');
    }
  }
}
$('query-form').addEventListener('submit',e=>{e.preventDefault();search();});
$('question').addEventListener('input',e=>e.target.setCustomValidity(''));
$('question').addEventListener('keydown',e=>{
  if(e.key==='Enter' && (e.ctrlKey || e.metaKey)){e.preventDefault();$('query-form').requestSubmit();}
});
document.querySelectorAll('[data-query]').forEach(button=>button.addEventListener('click',()=>{
  $('question').value=button.dataset.query;
  $('question').setCustomValidity('');
  $('query-form').requestSubmit();
}));
let currentView;
async function navigate(moveFocus=false) {
  const path=location.hash.slice(1);
  const view=['corpus','evaluation'].includes(path)?path:'playground';
  if (currentView && view!==currentView && (!path || path===view)) recordAction(view);
  currentView=view;
  $('playground').hidden=view!=='playground';$('reference').hidden=view==='playground';
  for(const link of document.querySelectorAll('[data-view]')) {
    if(link.dataset.view===view) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  const titles={playground:'Retrieval playground',corpus:'Source corpus',evaluation:'Retrieval evaluation'};
  document.title=titles[view]+' · ContextRoute';
  if(view!=='playground'){
    const region=el('div');$('reference').replaceChildren(region);
    try {await showReference(view,region);}
    catch {region.replaceChildren(el('p','error','This view could not load. Refresh the page to retry.'));}
  }
  if(moveFocus && location.hash.slice(1)===view){$('main').focus({preventScroll:true});window.scrollTo(0,0);}
}
window.addEventListener('hashchange',()=>navigate(true));
document.querySelector('.skip').addEventListener('click',e=>{e.preventDefault();$('main').focus();});
const initialQuestion=new URLSearchParams(location.search).get('q');
if (initialQuestion && initialQuestion.length<=500) $('question').value=initialQuestion;
navigate();
