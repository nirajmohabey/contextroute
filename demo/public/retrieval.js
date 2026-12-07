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
function showHits(sample,version) {
  get('managed-detail').textContent='Recorded top '+sample.hits.length+' · '+Math.round(sample.duration_ms)+' ms for this managed query. Open a passage to check the citation.';
  get('compare').href=playground(sample.query);
  const results = sample.hits.map(hit=>{
    const item=element('li'), details=element('details'), summary=element('summary',hit.file+' · '+hit.chunk_id);
    details.append(summary);
    details.addEventListener('toggle',async()=>{
      if (!details.open || details.dataset.loaded) return;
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
  const managed = await json('/databricks-retrieval.json');
  if(managed.corpus_version !== benchmark.corpusVersion || !managed.queries?.length) throw new Error('Different corpus or empty run');
  get('managed-status').textContent=managed.engine+' returned results for '+managed.queries.length+' questions over '+managed.passage_count+
    ' passages on '+managed.recorded_at.slice(0,10)+'. These results were recorded in '+managed.platform+'. Opening a citation reads the same version of the playground corpus.';
  const picker=get('managed-case');
  for(const sample of managed.queries) picker.add(new Option(sample.query,sample.id));
  const update=()=>showHits(managed.queries[picker.selectedIndex],managed.corpus_version);
  picker.addEventListener('change',update); update();
  get('managed').hidden=false;
}
showBenchmark().then(report=>showManaged(report).catch(()=>{
  get('managed-status').textContent='A matching managed run is unavailable. The local evaluation and live playground remain available.';
})).catch(()=>{
  get('coverage').textContent='The benchmark could not be loaded. Refresh the page to retry.';
  get('managed-status').textContent='The corpus version could not be verified.';
});
