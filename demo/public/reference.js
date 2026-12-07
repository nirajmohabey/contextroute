export const snapshot = 'https://github.com/nirajmohabey/contextroute/blob/9e9dee0452a2c43d75b6aad043a5ecd0fbcd8703/';
const categories = { all: 'All sources', documentation: 'Documentation', forums: 'Forums', blogs: 'Blogs' };
const types = { documentation: 'Documentation', forums: 'Forum', blogs: 'Blog' };
let referenceData;
let benchmarkData;

function el(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function sourceLink(label, file) {
  const link = el('a', 'ref-link', label);
  link.href = snapshot + file;
  return link;
}

function intro(title, description) {
  const header = el('header', 'ref-intro');
  header.append(el('h1', '', title), el('p', '', description));
  return header;
}

function documentEntry(doc) {
  const entry = el('details', 'ref-doc');
  const summary = document.createElement('summary');
  const icon = el('span', 'ref-doc-icon');
  icon.setAttribute('aria-hidden', 'true');
  const identity = el('span', 'ref-identity');
  identity.append(el('strong', 'ref-doc-title', doc.title), el('span', 'ref-file', doc.file.split('/').pop()));
  const chevron = el('span', 'ref-chevron');
  chevron.setAttribute('aria-hidden', 'true');
  summary.append(icon, identity, el('span', 'ref-type', types[doc.category]), chevron);
  const preview = el('div', 'ref-preview');
  preview.append(el('h2', '', doc.heading));
  for (const part of doc.excerpt) preview.append(el('p', '', part));
  preview.append(sourceLink('Read full source on GitHub', doc.file));
  entry.append(summary, preview);
  return entry;
}

function agentAccess() {
  const box = el('section', 'ref-notes');
  box.append(el('h2', '', 'Agent access'));
  const description = el('p', '', 'Connect an MCP client to the public, read-only endpoint over Streamable HTTP. Use ');
  description.append(el('code', '', 'search_support'), document.createTextNode(' to search and '),
    el('code', '', 'get_passage'), document.createTextNode(' to retrieve a cited passage.'));
  const controls = el('div', 'ref-endpoint');
  const url = el('input', 'ref-endpoint-url');
  url.readOnly = true;
  url.value = 'https://contextroute.vercel.app/api/mcp';
  url.setAttribute('aria-label', 'MCP endpoint URL');
  const copy = el('button', 'ref-filter', 'Copy URL');
  copy.type = 'button';
  const status = el('span', 'ref-copy-status');
  status.setAttribute('role', 'status');
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(url.value);
      status.textContent = 'URL copied.';
    } catch {
      url.focus();
      url.select();
      status.textContent = 'URL selected. Use your device’s copy command.';
    }
  });
  controls.append(url, copy);
  box.append(description, controls, status);
  return box;
}

function corpus(data, section) {
  section.append(intro('Source corpus', 'Explore the fictional support documents, forum threads, and blog posts that ContextRoute searches.'));
  const controls = el('div', 'ref-controls');
  const filterGroup = el('div', 'ref-filters');
  filterGroup.setAttribute('role', 'group');
  filterGroup.setAttribute('aria-label', 'Source type');
  const search = el('input', 'ref-search');
  search.type = 'search';
  search.placeholder = 'Search sources…';
  search.setAttribute('aria-label', 'Search sources by title or filename');
  const results = el('p', 'ref-results');
  results.setAttribute('role', 'status');
  const list = el('div', 'ref-list');
  let selected = 'all';
  const buttons = new Map();

  function filter() {
    const query = search.value.trim().toLowerCase();
    const matches = data.documents.filter((doc) =>
      (selected === 'all' || doc.category === selected) &&
      (doc.title + ' ' + doc.file.split('/').pop()).toLowerCase().includes(query));
    results.textContent = `${matches.length} ${matches.length === 1 ? 'source' : 'sources'}`;
    for (const [key, btn] of buttons) btn.setAttribute('aria-pressed', String(key === selected));
    list.replaceChildren(...matches.map(documentEntry));
    if (!matches.length) list.append(el('p', 'ref-empty', 'No matching sources. Try another title or source type.'));
  }

  for (const [key, label] of Object.entries(categories)) {
    const button = el('button', 'ref-filter', label);
    button.type = 'button';
    button.addEventListener('click', () => { selected = key; filter(); });
    buttons.set(key, button);
    filterGroup.append(button);
  }
  search.addEventListener('input', filter);
  controls.append(filterGroup, search);
  section.append(controls, results, list, agentAccess());
  filter();
}

const strategyNames = { weighted: 'Weighted hybrid', rrf: 'Reciprocal rank fusion', lexical: 'BM25 keyword search' };

function comparison(report) {
  const section = el('section', 'ref-chart ref-comparison');
  const {original, challenge} = report.datasets;
  section.append(el('h2', '', 'Retrieval strategy comparison'),
    el('p', 'ref-description', 'All three strategies searched the same collection. The original set has ' + original.count + ' source-labelled questions. The challenge adds ' + challenge.positiveCount + ' questions with passage-level evidence and ' + challenge.negativeCount + ' questions outside the corpus.'));
  const table = el('table', 'ref-table ref-comparison-table');
  const caption = el('caption', 'ref-sr', 'Benchmark results for the three ranking strategies');
  const head = table.createTHead().insertRow();
  for (const label of ['Measure', ...Object.values(strategyNames)]) {
    const cell = el('th', '', label);
    cell.scope = 'col';
    head.append(cell);
  }
  const body = table.createTBody();
  const metrics = [
    ['Gold source Hit@5', s => s.original.sourceHits + ' / ' + s.original.count],
    ['Gold source MRR', s => s.original.sourceMRR.toFixed(4)],
    ['Challenge source Hit@5', s => s.challenge.sourceHits + ' / ' + s.challenge.positiveCount],
    ['Challenge evidence Hit@5', s => s.challenge.evidenceHits + ' / ' + s.challenge.positiveCount],
    ['Challenge evidence MRR', s => s.challenge.evidenceMRR.toFixed(4)],
    ['Unsupported queries with no passages', s => s.challenge.abstainedNegatives + ' / ' + s.challenge.negativeCount],
  ];
  for (const [label, value] of metrics) {
    const row = body.insertRow();
    const cell = el('th', '', label);
    cell.scope = 'row';
    row.append(cell);
    for (const key of Object.keys(strategyNames)) row.append(el('td', '', value(report.strategies[key])));
  }
  table.prepend(caption);
  const link = el('a', 'ref-link', 'View benchmark data (JSON)');
  link.href = new URL('./retrieval-benchmark.json', import.meta.url).href;
  section.append(table, el('p', 'ref-description', 'A source hit finds an expected file in the top five. An evidence hit also finds every labelled text fragment together in one passage. MRR averages the reciprocal rank of the first hit, counting a miss as zero.'), link);
  return section;
}

function caseExplorer(report) {
  const section = el('section', 'ref-chart ref-cases');
  section.append(el('h2', '', 'Inspect a benchmark question'));
  const controls = el('div', 'ref-case-controls');
  const set = el('select', '');
  const picker = el('select', '');
  for (const [key, label] of [['challenge', 'Evidence challenge'], ['original', 'Original gold set']]) {
    set.add(new Option(label, key));
  }
  for (const [label, input] of [['Question set', set], ['Question', picker]]) {
    const wrapper = el('label', '', label);
    wrapper.append(input);
    controls.append(wrapper);
  }
  const detail = el('div', 'ref-case-detail');
  const kinds = {paraphrase:'Paraphrase', 'exact-token':'Exact token', unsupported:'Unsupported', gold:'Original gold question'};
  function inspect() {
    const item = report.cases[set.value][Number(picker.value)];
    const labels = el('div', 'ref-case-labels');
    labels.append(el('h3', '', item.query), el('p', 'ref-case-kind', kinds[item.kind] || item.kind));
    if (item.expectedFiles.length) {
      labels.append(el('h4', '', 'Expected source files'), el('p', '', item.expectedFiles.join(', ')));
    } else {
      labels.append(el('p', '', 'This question has no supporting source in the corpus.'));
    }
    if (item.evidence.length) {
      labels.append(el('h4', '', 'Labelled evidence'));
      const list = el('ul', 'ref-fragments');
      for (const fragment of item.evidence) list.append(el('li', '', fragment));
      labels.append(list);
    }
    const results = el('div', 'ref-case-outcomes');
    for (const [key, name] of Object.entries(strategyNames)) {
      const outcome = item.results[key];
      const panel = el('div', 'ref-case-outcome');
      panel.append(el('h4', '', name));
      if (item.kind === 'unsupported') {
        panel.append(el('p', '', outcome.abstained ? 'Abstained · no passages returned' : 'False positive · returned passages'));
      } else {
        panel.append(el('p', '', outcome.sourceRank ? 'First expected source at rank ' + outcome.sourceRank : 'Expected source missed'));
        if (item.evidence.length) panel.append(el('p', '', outcome.evidenceRank ? 'First matching evidence at rank ' + outcome.evidenceRank : 'Labelled evidence missed'));
      }
      if (outcome.files.length) {
        const ranks = el('details', 'ref-case-retrieved');
        ranks.append(el('summary', '', 'Retrieved sources (' + outcome.files.length + ')'));
        const list = el('ol', '');
        for (const file of outcome.files) list.append(el('li', '', file));
        ranks.append(list);
        panel.append(ranks);
      }
      if (outcome.evidencePassage) {
        const evidence = el('details', 'ref-case-retrieved');
        evidence.append(el('summary', '', 'Matching passage'), el('blockquote', '', outcome.evidencePassage));
        panel.append(evidence);
      }
      if (outcome.answerSelection) {
        const quotes = el('details', 'ref-case-retrieved');
        quotes.append(el('summary', '', 'Answer selection'));
        for (const [key, label] of [['ungated', 'Without gate'], ['crossEncoder', 'Cross-encoder gate']]) {
          const selected = outcome.answerSelection[key];
          if (!selected) continue;
          quotes.append(el('h5', '', label));
          if (!selected.answered) {
            quotes.append(el('p', '', 'No answer quoted.'));
            continue;
          }
          quotes.append(el('p', '', 'Passage ' + selected.rank + ' · ' + selected.file));
          if (selected.evidenceMatched != null) quotes.append(el('p', '', selected.evidenceMatched ? 'Quote contains the labelled evidence.' : 'Quote missed the labelled evidence.'));
          quotes.append(el('blockquote', '', selected.text));
        }
        panel.append(quotes);
      }
      results.append(panel);
    }
    detail.replaceChildren(labels, results);
  }
  function changeSet() {
    picker.replaceChildren(...report.cases[set.value].map((item, i) => new Option(item.query, String(i))));
    inspect();
  }
  picker.addEventListener('change', inspect);
  set.addEventListener('change', changeSet);
  changeSet();
  section.append(controls, detail);
  return section;
}

function answerComparison(report) {
  const section = el('section', 'ref-chart ref-cases');
  section.append(el('h2', '', 'Answer selection'),
    el('p', 'ref-description', 'A cross-encoder scores the retrieved passages against the question before the Playground quotes a source. The comparison below uses the same ranked passages for both selectors.'));
  const picker = el('select', '');
  for (const [key, label] of Object.entries(strategyNames)) picker.add(new Option(label, key));
  const label = el('label', '', 'Ranking used for comparison');
  label.append(picker);
  const controls = el('div', 'ref-case-controls ref-answer-controls');
  controls.append(label);
  const table = el('table', 'ref-table ref-comparison-table');
  const caption = el('caption', 'ref-sr', 'Answer selection on supported and unsupported challenge questions');
  const head = table.createTHead().insertRow();
  for (const text of ['Challenge outcome', 'Without gate', 'Cross-encoder gate']) {
    const column = el('th', '', text);
    column.scope = 'col';
    head.append(column);
  }
  table.prepend(caption);
  const body = table.createTBody();
  const tradeoff = el('p', 'ref-conclusion');
  function update() {
    body.replaceChildren();
    const challenge = report.strategies[picker.value].challenge;
    const metrics = [
      ['Supported questions answered', 'positivesAnswered', challenge.positiveCount],
      ['Quotes containing all labelled evidence', 'positiveEvidenceAnswers', challenge.positiveCount],
      ['Unsupported questions answered', 'negativesAnswered', challenge.negativeCount],
      ['Unsupported answers withheld', 'negativesAbstained', challenge.negativeCount],
    ];
    for (const [text, key, total] of metrics) {
      const row = body.insertRow();
      const title = el('th', '', text);
      title.scope = 'row';
      row.append(title);
      for (const policy of ['ungated', 'crossEncoder']) {
        row.append(el('td', '', challenge.answerSelection[policy][key] + ' / ' + total));
      }
    }
    const gate = challenge.answerSelection.crossEncoder;
    tradeoff.textContent = 'The gate withheld answers on ' + gate.negativesAbstained + ' of ' + challenge.negativeCount
      + ' unsupported questions and ' + (challenge.positiveCount - gate.positivesAnswered) + ' of ' + challenge.positiveCount + ' supported questions.';
  }
  picker.addEventListener('change', update);
  update();
  section.append(controls, table, tradeoff, el('p', 'ref-description', 'The evidence check measures whether the quoted text contains all labelled fragments from an expected file.'));
  return section;
}

function evaluation(data, report, section) {
  section.append(intro('Retrieval evaluation', 'Compare weighted hybrid, reciprocal rank fusion and BM25 keyword search. Inspect the labels and returned sources for each question in this fixed synthetic benchmark.'));
  section.append(comparison(report));
  if (report.strategies.weighted.challenge.answerSelection) section.append(answerComparison(report));
  section.append(caseExplorer(report));
  reranking(data, section);
}

function reranking(data, section) {
  const heading = el('div', 'ref-section-heading');
  heading.append(el('h2', '', 'Original reranking benchmark'), el('p', 'ref-description', 'The original Python engine compared cross-encoder weights on ' + data.questions + ' synthetic questions with expected intents and source files.'));
  section.append(heading);
  const baseline = data.sweep[0];
  const stats = el('dl', 'ref-stats');
  const metrics = [
    ['Intent matches', data.intentsMatched + ' / ' + data.questions],
    ['Baseline Hit@5', Math.round(baseline.hit_at_5 * 100) + '%'],
    ['Baseline MRR', String(baseline.mrr)],
  ];
  for (const [name, value] of metrics) {
    const item = el('div', 'ref-stat');
    item.append(el('dt', '', name), el('dd', '', value));
    stats.append(item);
  }
  const chart = el('section', 'ref-chart');
  chart.append(el('h3', '', 'Reranking comparison'), el('p', 'ref-description', 'Mean reciprocal rank (MRR) rewards systems that put a matching source closer to the top. A score of 1 means the first result matched on every question.'));
  const table = el('table', 'ref-table');
  const caption = el('caption', 'ref-sr', 'Mean reciprocal rank and Hit@5 by reranker weight');
  const thead = document.createElement('thead');
  const headerRow = document.createElement('tr');
  for (const name of ['Reranker weight', 'MRR', 'Hit@5']) headerRow.append(el('th', '', name));
  thead.append(headerRow);
  const body = document.createElement('tbody');
  for (const row of data.sweep) {
    const tr = document.createElement('tr');
    const name = el('th', '', row.mode === 'no_rerank' ? 'Off (baseline)' : row.alpha);
    name.scope = 'row';
    const score = document.createElement('td');
    const group = el('span', 'ref-score');
    const meter = el('meter', 'ref-meter');
    meter.min = 0;
    meter.max = 1;
    meter.value = row.mrr;
    meter.setAttribute('aria-hidden', 'true');
    group.append(meter, el('span', '', String(row.mrr)));
    score.append(group);
    tr.append(name, score, el('td', '', Math.round(100 * row.hit_at_5) + '%'));
    body.append(tr);
  }
  table.append(caption, thead, body);
  chart.append(table, el('p', 'ref-conclusion', 'Giving the cross-encoder a weight of 0.3 matched the baseline. Increasing its weight moved the first relevant source lower in the results on average.'));
  const notes = el('div', 'ref-notes');
  notes.append(el('h2', '', 'What the benchmark measures'), el('p', '', 'Hit@5 counts questions with an expected source among the first five passages. These scores come from running the original Python engine on the fixed sample. Answer accuracy and real-world performance were outside the evaluation.'));
  const links = el('div', 'ref-links');
  const method = el('a', 'ref-link', 'Methodology');
  method.href = 'https://github.com/nirajmohabey/contextroute#evaluation-methodology';
  links.append(sourceLink('Gold questions', 'evaluation/gold_set.json'), sourceLink('Evaluation script', 'evaluation/evaluate.py'), method);
  notes.append(links);
  section.append(stats, chart, notes);
}

export async function showReference(view, container) {
  const section = el('section', 'cr-ref');
  container.replaceChildren(section);
  const status = el('p', 'ref-results', 'Loading…');
  status.setAttribute('role', 'status');
  section.append(status);
  try {
    referenceData ??= fetch(new URL('./reference-data.json', import.meta.url)).then((response) => {
      if (!response.ok) throw new Error('Unable to load reference data.');
      return response.json();
    });
    if (view === 'evaluation') {
      benchmarkData ??= fetch(new URL('./retrieval-benchmark.json', import.meta.url)).then(response => {
        if (!response.ok) throw new Error('Unable to load benchmark data.');
        return response.json();
      });
    }
    const [data, report] = await Promise.all([referenceData, view === 'evaluation' ? benchmarkData : null]);
    section.replaceChildren();
    if (view === 'corpus') corpus(data, section);
    else evaluation(data, report, section);
  } catch {
    referenceData = undefined;
    if (view === 'evaluation') benchmarkData = undefined;
    status.textContent = 'The reference data could not be loaded.';
    const retry = el('button', 'ref-filter', 'Try again');
    retry.type = 'button';
    retry.addEventListener('click', () => showReference(view, container));
    section.replaceChildren(status, retry);
  }
}
