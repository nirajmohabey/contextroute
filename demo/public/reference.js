const snapshot = 'https://github.com/nirajmohabey/contextroute/blob/9e9dee0452a2c43d75b6aad043a5ecd0fbcd8703/';
const categories = { all: 'All sources', documentation: 'Documentation', forums: 'Forums', blogs: 'Blogs' };
const types = { documentation: 'Documentation', forums: 'Forum', blogs: 'Blog' };
let referenceData;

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
  section.append(controls, results, list);
  filter();
}

function evaluation(data, section) {
  section.append(intro('Retrieval evaluation', 'The original Python benchmark compares retrieval settings on ' + data.questions + ' synthetic support questions. Each question names an expected intent and one or more acceptable source files.'));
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
  chart.append(el('h2', '', 'Reranking comparison'), el('p', 'ref-description', 'Mean reciprocal rank (MRR) rewards systems that put a matching source closer to the top. A score of 1 means the first result matched on every question.'));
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
    const data = await referenceData;
    section.replaceChildren();
    if (view === 'corpus') corpus(data, section);
    else evaluation(data, section);
  } catch {
    referenceData = undefined;
    status.textContent = 'The reference data could not be loaded.';
    const retry = el('button', 'ref-filter', 'Try again');
    retry.type = 'button';
    retry.addEventListener('click', () => showReference(view, container));
    section.replaceChildren(status, retry);
  }
}
