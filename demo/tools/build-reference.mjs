import { mkdir, readFile, readdir, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../../', import.meta.url));
const read = (name) => readFile(path.join(root, name), 'utf8');
const excerpts = {
  'api_reference.md': 'Transcription',
  'hipaa_compliance.md': 'Workforce Training',
  'user_guide.md': 'Integration Capabilities',
  'ai_improvements_2024.md': 'Enhanced Voice Recognition',
  'ehr_integration_guide.md': 'Primary Integrations',
  'security_best_practices.md': 'HIPAA Compliance',
};

function markdownPreview(source, filename) {
  const lines = source.trim().split(/\r?\n/);
  const heading = excerpts[filename];
  const start = lines.findIndex((line) => line.replace(/^#+\s+/, '') === heading);
  if (start < 0) throw new Error(`Missing excerpt section in ${filename}`);
  const excerpt = [];
  for (const line of lines.slice(start + 1)) {
    if (line.startsWith('#')) break;
    if (line.trim()) excerpt.push(line.replace(/\*\*|`/g, '').replace(/^- /, '• '));
  }
  return { title: lines[0].replace(/^#\s+/, ''), heading, excerpt };
}

const documents = [];
for (const category of ['documentation', 'forums', 'blogs']) {
  for (const filename of (await readdir(path.join(root, 'data', category))).sort()) {
    if (!/\.(md|json)$/.test(filename)) continue;
    const file = `data/${category}/${filename}`;
    const source = await read(file);
    let preview;
    if (category === 'forums') {
      const thread = JSON.parse(source);
      preview = {
        title: thread.title,
        heading: 'Opening post',
        excerpt: thread.content.replace(/\*\*/g, '').split(/\n\s*\n/),
      };
    } else {
      preview = markdownPreview(source, filename);
    }
    if (!preview.excerpt.length) throw new Error(`Empty excerpt in ${file}`);
    documents.push({ file, category, ...preview });
  }
}

const gold = JSON.parse(await read('evaluation/gold_set.json'));
// Produce these two files with evaluation.evaluate and evaluation.evaluate --rerank-sweep.
const summary = JSON.parse(await read('evaluation/results/summary.json'));
const sweep = JSON.parse(await read('evaluation/results/rerank_sweep.json'));
if (gold.items.length !== summary.n_queries || summary.k !== 5 ||
    sweep[0]?.mode !== 'no_rerank' || sweep[0].mrr !== summary.mrr_no_rerank) {
  throw new Error('The evaluation summary, sweep, and gold questions must describe the same run.');
}
const data = {
  documents,
  questions: summary.n_queries,
  intentsMatched: Math.round(summary.intent_accuracy * summary.n_queries),
  sweep,
};
const out = path.join(root, 'demo', 'public');
await mkdir(out, { recursive: true });
await writeFile(path.join(out, 'reference-data.json'), JSON.stringify(data, null, 2) + '\n');
