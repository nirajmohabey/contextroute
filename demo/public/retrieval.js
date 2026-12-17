const initialHash = location.hash;
const metrics = import('./demo-events.js')
  .then(({startPortfolioDemoMetrics}) => startPortfolioDemoMetrics(window, initialHash))
  .catch(() => undefined);
function recordAction(action) {
  metrics.then(record => record?.(action));
}

const get = id => document.getElementById(id);
function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}
async function json(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error('Data unavailable');
  return response.json();
}
function playground(query) {
  return '/?' + new URLSearchParams({q:query});
}
async function showBenchmark() {
  const report = await json('/retrieval-benchmark.json');
  const {original, challenge} = report.datasets;
  get('coverage').textContent = original.count + ' original questions tested source selection. ' +
    challenge.positiveCount + ' challenge questions identified the evidence a passage should contain. Another ' +
    challenge.negativeCount + ' asked for information outside the corpus.';
  const table = element('table');
  table.setAttribute('aria-label','Recorded search and answer results');
  const header = table.createTHead().insertRow();
  const names = {weighted:'Weighted hybrid',rrf:'Reciprocal rank fusion',lexical:'BM25 keywords'};
  for (const label of ['Measure',...Object.values(names)]) {
    const th = element('th',label); th.scope='col'; header.append(th);
  }
  const body = table.createTBody();
  const measures = [
    ['Source in top five',s=>s.original.sourceHits+'/'+original.count],
    ['Evidence in top five',s=>s.challenge.evidenceHits+'/'+challenge.positiveCount],
    ['Quotes with labeled evidence',s=>s.challenge.answerSelection.crossEncoder.positiveEvidenceAnswers+'/'+challenge.positiveCount],
    ['Unsupported answers withheld',s=>s.challenge.answerSelection.crossEncoder.negativesAbstained+'/'+challenge.negativeCount],
    ['p95 query time',s=>s.latencyMs.p95+' ms'],
  ];
  for (const [measure,format] of measures) {
    const row=body.insertRow(), title=element('th',measure); title.scope='row'; row.append(title);
    for(const method of Object.keys(names)) row.append(element('td',format(report.strategies[method])));
  }
  get('metrics').replaceChildren(table);
  get('timing').textContent='p95 is the 95th percentile of query times in this warm local run. The answer selector checks the ranked passages before quoting one.';
  const different = report.weightedVsLexical.weightedEarlier.find(item=>item.lexicalRank === null);
  if (different) {
    const link = element('a',different.query); link.href=playground(different.query);
    get('example').append(link,document.createTextNode(' Weighted hybrid found the labeled evidence at rank '+different.weightedRank+'. The keyword top five missed it.'));
  }
  return report;
}
function showHits(sample,version,scoreLabel) {
  const match=sample.expected_match_in_top5 === undefined ? 'These passages were ranked by exact cosine similarity in the SQL warehouse.' : sample.expected_match_in_top5 === null
    ? 'This question has no labeled answer in the corpus. The nearest-neighbor search still returns passages.'
    : sample.expected_match_in_top5
      ? 'The top five contain a match for this question’s label.'
      : 'The top five missed this question’s label.';
  const timing=Number.isFinite(sample.duration_ms) ? ' · '+Math.round(sample.duration_ms)+' ms including the operator’s network round trip' : '';
  get('managed-detail').textContent='Recorded top '+sample.hits.length+timing+'. '+match;
  get('compare').href=playground(sample.query);
  const results = sample.hits.map(hit=>{
    const item=element('li'), details=element('details'), summary=element('summary',hit.file+' · '+hit.chunk_id);
    details.append(summary);
    if (Number.isFinite(hit.score)) {
      const score = element('p',scoreLabel+' '+hit.score.toFixed(4));
      score.className='report-note';
      details.append(score);
    }
    details.addEventListener('toggle',async()=>{
      if (!details.open) return;
      recordAction('open_passage');
      if (details.dataset.loaded) return;
      details.dataset.loaded='true';
      const quote=element('blockquote','Loading passage…'); details.append(quote);
      const url='/api/query?'+new URLSearchParams({chunk_id:hit.chunk_id,corpus_version:version});
      try {
        const passage=await json(url);
        if(passage.corpus_version!==version || passage.chunk_id!==hit.chunk_id) throw new Error('Citation mismatch');
        quote.textContent=passage.text;
        const link=element('a','Open versioned passage (JSON)'); link.href=url; details.append(link);
      } catch { quote.textContent='This version of the cited passage is unavailable.'; }
    });
    item.append(details); return item;
  });
  get('managed-hits').replaceChildren(...results);
}
async function showManaged(benchmark) {
  const {runs}=await json('/managed-runs.json');
  const reports=await Promise.all(runs.map(run=>json(run.path)));
  if(!runs.length || reports.some(report=>report.corpus_version!==benchmark.corpusVersion || !report.queries?.length)) throw new Error('Different corpus or empty run');
  const picker=get('managed-case'), engines=get('managed-engine');
  const answerable=new Set(benchmark.cases.challenge.filter(item=>item.expectedFiles.length).map(item=>item.id));
  for(const run of runs) engines.add(new Option(run.label,run.path));
  get('engine-choice').hidden=runs.length<2;
  const initialCase=new URLSearchParams(location.search).get('case');
  const update=()=>{
    const report=reports[engines.selectedIndex];
    const scoreLabel=report.query_type==='EXACT_COSINE' ? 'Cosine similarity' : 'Databricks AI Search score';
    showHits(report.queries[picker.selectedIndex],report.corpus_version,scoreLabel);
  };
  const changeEngine=()=>{
    const report=reports[engines.selectedIndex], selected=picker.value || initialCase;
    picker.replaceChildren(...report.queries.map(sample=>new Option(sample.query,sample.id)));
    if(report.queries.some(sample=>sample.id===selected)) picker.value=selected;
    const evidenceHits=report.queries.filter(sample=>answerable.has(sample.id) && sample.expected_match_in_top5).length;
    get('managed-status').textContent=report.engine+' returned results for '+report.queries.length+' questions over '+report.passage_count+
      ' passages on '+report.recorded_at.slice(0,10)+' in '+report.platform+'. Its top five included the labeled evidence on '+
      evidenceHits+' of '+answerable.size+' answerable challenge questions. Open a result to read its source and score.';
    get('managed-json').href=runs[engines.selectedIndex].path;
    update();
  };
  picker.addEventListener('change',()=>{ update(); recordAction('select_case'); });
  engines.addEventListener('change',()=>{ changeEngine(); recordAction('change_engine'); });
  changeEngine();
  get('managed').hidden=false;
}
showBenchmark().then(report=>showManaged(report).catch(()=>{
  get('managed-status').textContent='A matching managed run is unavailable. The local evaluation and live playground remain available.';
})).catch(()=>{
  get('coverage').textContent='The benchmark could not be loaded. Refresh the page to retry.';
  get('managed-status').textContent='The corpus version could not be verified.';
});
