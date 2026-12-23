'use strict';

const $ = id => document.getElementById(id);
const source = $('source');
const percent = (score, digits = 1) => (score * 100).toFixed(digits) + '%';
const count = value => Intl.NumberFormat('en').format(value);
const MODES = { hybrid: 'Hybrid', codebert: 'CodeBERT', ast: 'AST only' };
const ROUTES = { analyzer: 'Analyzer', functions: 'Function explorer', examples: 'Example library', growth: 'Growth explorer', models: 'Model lab', experiments: 'Experiment lab', guide: 'Project guide' };
const COLORS = { ast: '#a78bed', codebert: '#7655d7', hybrid: '#5e3dc9' };
const state = { page: 'analyzer', key: null, ready: false, busy: false, sample: null, name: '', mode: 'auto',
  tab: 'evidence', report: null, history: [], line: 0, filter: 'All examples', evaluation: null, evalMode: 'hybrid' };
let draftRevision = 0;
let draftTimer;
let queuedExample;
let draftWrite = Promise.resolve();

function desktopWorkspace(body) {
  return fetch('/api/workspace', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Workbench-Key': state.key },
    body: JSON.stringify(body),
    keepalive: true
  }).then(async response => {
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Workspace unavailable');
    return result;
  });
}

function scheduleDraft() {
  const revision = ++draftRevision;
  if (!state.desktop) return;
  const draft = { source: source.value, name: state.name };
  const status = $('draft-status');
  status.textContent = 'Saving draft…';
  clearTimeout(draftTimer);
  draftTimer = setTimeout(() => {
    draftWrite = draftWrite.then(async () => {
      try {
        await desktopWorkspace(draft);
        if (revision === draftRevision) status.textContent = 'Draft saved locally';
      } catch {
        if (revision === draftRevision) status.textContent = 'Draft could not be saved';
      }
    });
  }, 180);
}

function el(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content !== undefined) node.textContent = content;
  return node;
}

function button(label, action, styles = 'button button-small') {
  const element = el('button', styles, label);
  element.type = 'button';
  element.addEventListener('click', action);
  return element;
}

function link(label, href, styles = '') {
  const element = el('a', styles, label);
  element.href = href;
  return element;
}

function selectMode(mode) {
  state.mode = mode;
  renderPrediction();
  renderResultsBar();
}

const keywords = new Set('and as assert async await break case class continue def del elif else except False finally for from global if import in is lambda match None nonlocal not or pass raise return True try while with yield'.split(' '));
const builtins = new Set('range len enumerate zip list set dict tuple sorted min max sum any all int str print bool'.split(' '));
const syntaxPattern = /#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b[0-9]+(?:\.[0-9]+)?\b|\b[A-Za-z_]\w*\b/g;

function renderEditor() {
  const code = source.value.split('\n');
  const lines = document.createDocumentFragment();
  const numbers = document.createDocumentFragment();
  const visible = code.slice(0, 2000);
  for (const [index, text] of visible.entries()) {
    const active = state.line === index + 1;
    const rendered = el('span', 'code-line' + (active ? ' active-line' : ''));
    let cursor = 0;
    for (const match of text.matchAll(syntaxPattern)) {
      rendered.append(text.slice(cursor, match.index));
      const token = match[0];
      let kind = '';
      if (token.startsWith('#')) kind = 'comment';
      else if (token.startsWith('"') || token.startsWith("'")) kind = 'string';
      else if (/^\d/.test(token)) kind = 'number';
      else if (keywords.has(token)) kind = 'keyword';
      else if (builtins.has(token)) kind = 'builtin';
      rendered.append(kind ? el('span', 'syntax-' + kind, token) : token);
      cursor = match.index + token.length;
    }
    rendered.append(text.slice(cursor) || '\u200b');
    lines.append(rendered);
    numbers.append(el('div', active ? 'active-line' : '', String(index + 1)));
  }
  if (visible.length < code.length) lines.append(el('span', '', code.slice(visible.length).join('\n')));
  $('highlight').replaceChildren(lines);
  $('line-numbers').replaceChildren(numbers);
  $('source-size').textContent = code.length + (code.length === 1 ? ' line' : ' lines') + ' · ' + count(new TextEncoder().encode(source.value).length) + ' bytes';
  syncScroll();
}

function syncScroll() {
  $('highlight').scrollTop = source.scrollTop;
  $('highlight').scrollLeft = source.scrollLeft;
  $('line-numbers').scrollTop = source.scrollTop;
}

function jumpToLine(line) {
  const lines = source.value.split('\n');
  if (line < 1 || line > lines.length) return;
  state.line = line;
  renderEditor();
  const start = lines.slice(0, line - 1).reduce((total, item) => total + item.length + 1, 0);
  source.focus({ preventScroll: true });
  source.setSelectionRange(start, start + lines[line - 1].length);
  source.scrollTop = Math.max(0, (line - 3) * 23);
  syncScroll();
  for (const item of document.querySelectorAll('.evidence-item')) item.setAttribute('aria-pressed', String(Number(item.dataset.line) === line));
  $('code-shell').scrollIntoView({ block: 'nearest', behavior: 'instant' });
}

const layoutTabs = ['evidence', 'findings', 'models', 'features'];
let layoutRevision = 0;
let layoutWrite = Promise.resolve();

function currentLayout() {
  return {compact: document.body.classList.contains('compact'), tab: state.tab};
}

function saveLayout() {
  layoutRevision++;
  const layout = currentLayout();
  if (state.desktop) {
    layoutWrite = layoutWrite.catch(() => {}).then(() =>
      desktopWorkspace({action:'write_layout', ...layout}));
    layoutWrite.catch(() => toast('Layout preferences could not be saved'));
  } else {
    try { localStorage.setItem('analyzer-layout', JSON.stringify(layout)); } catch {}
  }
}

function applyLayout(layout) {
  document.body.classList.toggle('compact', layout?.compact === true);
  $('collapse').setAttribute('aria-expanded', String(!document.body.classList.contains('compact')));
  state.tab = layoutTabs.includes(layout?.tab) ? layout.tab : 'evidence';
  renderDetails();
  refreshCharts();
}

function setPresentation(active) {
  document.body.classList.toggle('presentation', active);
  $('presentation').setAttribute('aria-pressed', String(active));
  $('presentation').textContent = active ? 'Exit presentation' : 'Present';
}

function openSourcePreview(line) {
  const code = source.value;
  const lines = code.split('\n');
  if (!Number.isInteger(line) || line < 1 || line > lines.length) return;
  const preview = $('source-preview');
  $('source-preview-title').textContent = 'Source around line ' + line;
  const rows = lines.slice(Math.max(0, line - 3), line + 2);
  $('source-preview-code').replaceChildren(...rows.map((text, index) => {
    const number = Math.max(1, line - 2) + index;
    const row = el('span', 'source-preview-line' + (number === line ? ' source-preview-current' : ''));
    row.append(el('span', 'scene-code-number', String(number)), document.createTextNode(text || ' '));
    return row;
  }));
  $('source-preview-go').onclick = () => {
    preview.close();
    if (source.value === code) jumpToLine(line);
  };
  preview.showModal();
}

function openResultTab(tab) {
  state.tab = tab;
  renderDetails();
  saveLayout();
  const control = $('tab-' + tab);
  control.focus({preventScroll:true});
  control.scrollIntoView({block:'start'});
}

function renderResultsBar() {
  const bar = $('analyzer-results-bar');
  const result = state.preview || state.report?.result;
  bar.hidden = !result;
  bar.replaceChildren();
  if (!result) return;
  const estimate = state.preview
    ? (state.preview.review?.length ? 'Static estimate needs review' : state.preview.symbolic?.bound || 'Static bound unavailable')
    : $('prediction-body').querySelector('.big-o')?.textContent || 'Estimate available';
  const review = result.review?.length || $('prediction-body').querySelector('.score-warning');
  const summary = el('div', 'results-bar-summary');
  summary.append(el('strong', '', estimate));
  if (review) summary.append(el('span', 'results-bar-review', 'Review suggested'));
  const links = el('div', 'results-bar-links');
  links.append(button('Evidence', () => openResultTab('evidence')));
  links.append(button('Optimizations (' + result.findings.length + ')', () => openResultTab('findings')));
  if (state.report) links.append(button('Model scores', () => {
    const scores = document.querySelector('.result-scores');
    scores.tabIndex = -1;
    scores.focus({preventScroll:true});
    scores.scrollIntoView({block:'start'});
  }));
  bar.append(summary, links);
}
function showError(message, line, column) {
  const box = $('analysis-error');
  box.hidden = !message;
  box.replaceChildren();
  if (message) box.append(el('strong', '', line ? 'Line ' + line + (column ? ', column ' + column : '') + ' · ' : ''), el('span', '', message));
  if (message && line) box.append(button('Go to line', () => jumpToLine(line), 'ghost'));
}

function replaceSource(code, name, sample = null, report = null) {
  source.value = code;
  source.scrollTop = 0;
  source.scrollLeft = 0;
  state.line = 0;
  state.name = name;
  state.sample = sample;
  state.report = report;
  state.preview = null;
  state.assumptionsRevision = (state.assumptionsRevision || 0) + 1;
  for (const [id, field] of [['fixed-lengths', 'fixed_lengths'], ['callback-costs', 'callback_costs']]) {
    $(id).value = Object.entries(report?.result.input_assumptions?.[field] || {})
      .map(([parameter, value]) => parameter + '=' + value).join(', ');
  }
  $('sample-select').value = sample ? sample.id : '';
  $('editor-title').textContent = name;
  showError('');
  renderEditor();
  renderReport();
  scheduleDraft();
}

function loadExample(example, run = true) {
  replaceSource(example.code, example.file, example);
  state.mode = 'auto';
  renderReport();
  if (!run) return;
  if (state.busy) queuedExample = state.assumptionsRevision;
  else analyze();
}

function setBusy(value) {
  state.busy = value;
  $('analyze').disabled = value;
  $('quick-check').disabled = value;
  $('analyze').lastChild.textContent = value ? ' Analyzing…' : ' Analyze code';
  $('run-note').textContent = value ? 'Analyzing locally…'
    : state.report ? `${state.report.result.latency_ms} ms · locally` : 'Runs locally';
  renderReport(!value && Boolean(state.report));
}

async function connect() {
  const response = await fetch('/api/status');
  if (!response.ok) throw new Error('Could not connect to the local workbench.');
  const status = await response.json();
  state.key = status.key;
  state.ready = status.ready;
  const indicator = $('local-state');
  indicator.classList.toggle('offline', !status.ready);
  indicator.replaceChildren(el('i'), status.ready ? 'Local analysis' : 'Model setup needed');
  return status;
}

function readAssumptions() {
  const assumptions = {};
  for (const [id, field] of [['fixed-lengths', 'fixed_lengths'], ['callback-costs', 'callback_costs']]) {
    const input = $(id).value.trim();
    if (!input) continue;
    const values = new Map();
    for (const item of input.split(',')) {
      const parts = item.trim().split('=').map(value => value.trim());
      const [name, value] = parts;
      if (parts.length !== 2 || !name || !value || values.has(name)
          || (field === 'fixed_lengths' && !/^\d+$/.test(value))) {
        throw new Error('Enter one value per parameter, for example text=4 or key=constant.');
      }
      values.set(name, field === 'fixed_lengths' ? Number(value) : value);
    }
    assumptions[field] = Object.fromEntries(values);
  }
  return Object.keys(assumptions).length ? assumptions : undefined;
}

async function analyze(options) {
  const preview = options === 'preview';
  if (state.busy) return;
  const submitted = { code: source.value, name: state.name, sample: state.sample };
  if (!submitted.code.trim()) {
    showError('Add a Python snippet to analyze.');
    source.focus();
    return;
  }
  let assumptions;
  try {
    assumptions = readAssumptions();
  } catch (error) {
    showError(error.message);
    return;
  }
  const assumptionsRevision = state.assumptionsRevision;
  const isCurrent = () => submitted.code === source.value && submitted.name === state.name
    && assumptionsRevision === state.assumptionsRevision;
  showError('');
  state.report = null;
  state.preview = null;
  setBusy(true);
  try {
    if (!state.key) await connect();
    const response = await fetch(preview ? '/api/preview' : '/api/analyze', { method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Workbench-Key': state.key },
      body: JSON.stringify({ source: submitted.code, assumptions }) });
    const result = await response.json();
    const current = isCurrent();
    if (!response.ok) {
      if (current) {
        showError(result.error || 'Analysis failed.', result.line, result.column);
        if (result.tokens) $('analysis-error').append(button('Choose a function', openEditorOutline));
      }
      return;
    }
    const report = { ...submitted, result, date: new Date().toISOString() };
    if (preview) {
      if (current) state.preview = result;
      return;
    }
    state.history = [report, ...state.history.filter(item => item.code !== report.code ||
      JSON.stringify(item.result.input_assumptions || {}) !== JSON.stringify(result.input_assumptions || {}))].slice(0, 6);
    if (current) state.report = report;
  } catch (error) {
    if (isCurrent()) showError('The local app could not complete the request. Check that its launch window is running.');
  } finally {
    setBusy(false);
    const pending = queuedExample;
    queuedExample = undefined;
    if (pending === state.assumptionsRevision && state.sample && source.value === state.sample.code) analyze();
  }
}

function scoreBar(label, value, highlighted = false, color = '') {
  const row = el('div', 'prob-row' + (highlighted ? ' top' : ''));
  const track = el('span', 'prob-track');
  const fill = el('i');
  fill.style.width = percent(value);
  if (color) fill.style.background = color;
  track.append(fill);
  row.append(el('span', '', label), track, el('span', 'prob-value', percent(value)));
  return row;
}

function analysisFilm(trace, prediction, autoplay) {
  const panel = el('div', 'analysis-film');
  const stage = el('span');
  const canvas = el('canvas');
  canvas.setAttribute('aria-hidden', 'true');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const replay = button('Replay', start, 'ghost');
  replay.hidden = reduced.matches;
  const header = el('div');
  header.append(stage, replay);
  panel.append(header, canvas);
  const captions = ['Python source', 'Python tokens', 'AST · sample', 'Neural connections · schematic', 'Prediction'];
  const steps = el('div', 'film-steps');
  steps.setAttribute('role', 'group');
  steps.setAttribute('aria-label', 'Analysis replay stages');
  const stepButtons = ['Source', 'Tokens', 'Syntax tree', 'Network', 'Prediction'].map((name, index) =>
    button(name, () => seek(index), 'button button-small'));
  steps.append(...stepButtons);
  panel.append(steps);
  const layers = [3, 4, 2, 1];
  const network = [];
  const edges = [];
  let previous = [];
  layers.forEach((count, column) => {
    const current = [];
    for (let i = 0; i < count; i++) {
      const index = network.length;
      current.push(index);
      network.push([.14 + column * .24, (i + 1) / (count + 1)]);
      for (const parent of previous) edges.push([parent, index]);
    }
    previous = current;
  });
  const tree = [];
  const branches = [];
  trace.nodes.forEach(([name, parent, depth], index) => {
    const peers = trace.nodes.filter(node => node[2] === depth);
    const rank = trace.nodes.slice(0, index).filter(node => node[2] === depth).length;
    tree.push([(rank + .5) / peers.length, .16 + depth * .34, name]);
    if (parent >= 0) branches.push([parent, index]);
  });
  const tokens = trace.words.map((word, i) => [(.5 + i % 4) / 4, i < 4 ? .31 : .69, word]);
  const sourceLines = trace.lines.map((line, i) => [.5, .25 + i * .25, line]);
  const scenes = [sourceLines, tokens, tree, network, [[.5, .5, prediction]]];
  let frame, started, layout, settledStage, selectedStage;
  function seek(index) {
    cancelAnimationFrame(frame);
    selectedStage = index;
    settledStage = undefined;
    replay.textContent = 'Replay';
    draw(performance.now());
  }
  function draw(time) {
    if (!panel.isConnected || !canvas.offsetWidth) return;
    // Hold still frames without repainting the canvas until the next transition.
    const elapsedStage = Math.max(0, time - started);
    const hold = elapsedStage % 800 < 425 && elapsedStage < 2400;
    if (selectedStage === undefined && hold && !reduced.matches && layout && Math.round(layout.width) === canvas.offsetWidth &&
        settledStage === Math.floor(elapsedStage / 800)) {
      frame = requestAnimationFrame(draw);
      return;
    }
    if (!layout || Math.round(layout.width) !== canvas.offsetWidth) layout = canvasContext(canvas);
    if (!layout) return;
    const {ctx, width, height} = layout;
    const elapsed = selectedStage !== undefined ? selectedStage * 800 : reduced.matches ? 4000 : elapsedStage;
    const index = Math.min(4, Math.floor(elapsed / 800));
    const next = Math.min(4, index + 1);
    const progress = Math.max(0, (elapsed % 800 - 425) / 375);
    const mix = progress * progress * (3 - 2 * progress);
    const caption = captions[mix < .5 ? index : next];
    if (stage.textContent !== caption) {
      stage.textContent = caption;
      stepButtons.forEach((control, i) => control.setAttribute('aria-pressed', String(captions[i] === caption)));
    }
    ctx.clearRect(0, 0, width, height);
    const from = scenes[index], to = scenes[next];
    const points = Array.from({length:Math.max(from.length, to.length)}, (_, i) => {
      const a = from[i % from.length], b = to[i % to.length];
      return [(a[0] + (b[0]-a[0])*mix)*width, (a[1] + (b[1]-a[1])*mix)*height];
    });
    function layer(scene, opacity) {
      if (!opacity) return;
      ctx.globalAlpha = opacity;
      const links = scene === 2 ? branches : scene === 3 ? edges : [];
      for (const [a,b] of links) {
        ctx.beginPath();
        ctx.moveTo(...points[a]);
        ctx.lineTo(...points[b]);
        ctx.strokeStyle = '#74caff85';
        ctx.stroke();
        const pulse = (elapsed / 550 + a * .12) % 1;
        ctx.fillStyle = '#96fff3';
        ctx.beginPath();
        ctx.arc(...points[a].map((v,k) => v + (points[b][k]-v)*pulse), 1.8, 0, Math.PI*2);
        ctx.fill();
      }
      scenes[scene].forEach(([, ,text], i) => {
        const [x,y] = points[i];
        ctx.beginPath();
        if (scene === 3) {
          ctx.arc(x,y,5,0,Math.PI*2);
          ctx.fillStyle = i % 2 ? '#af96ff' : '#65e8ff';
          ctx.fill();
          return;
        }
        const limit = scene === 0 || scene === 4 ? width - 18 : width / 4 - 10;
        ctx.font = scene === 4 ? 'bold 22px Segoe UI' : '12px Consolas, monospace';
        if (scene === 1 || scene === 2) {
          const size = Math.min(limit,ctx.measureText(text).width) + 8;
          ctx.roundRect(x-size/2,y-11,size,22,6);
          ctx.fillStyle = '#243659';
          ctx.fill();
          ctx.strokeStyle = '#698ec9';
          ctx.stroke();
        }
        ctx.fillStyle = scene === 4 ? '#88f7ee' : '#e4edff';
        ctx.textAlign = scene === 0 ? 'left' : 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(text,scene === 0 ? 10 : x,y,limit);
      });
    }
    settledStage = mix === 0 ? index : undefined;
    layer(index, index === 4 ? 1 : 1-mix);
    if (index < 4) layer(next,mix);
    if (index < 4 && selectedStage === undefined && !reduced.matches) frame = requestAnimationFrame(draw);
    else replay.textContent = 'Replay';
  }
  function start() {
    cancelAnimationFrame(frame);
    settledStage = undefined;
    selectedStage = undefined;
    started = performance.now();
    replay.textContent = 'Restart';
    frame = requestAnimationFrame(draw);
  }
  if (autoplay && !reduced.matches) start();
  else started = -4000;
  new ResizeObserver(() => {
    if (canvas.offsetWidth && panel.isConnected) {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(draw);
    }
  }).observe(canvas);
  return panel;
}

function renderPrediction(autoplay = false) {
  const target = $('prediction-body');
  const report = state.report;
  $('model-tag').textContent = (MODES[state.mode] || 'Auto').toUpperCase() + ' MODEL';
  if (state.preview) {
    $('model-tag').textContent = 'STATIC CHECK';
    const { symbolic, evidence } = state.preview;
    const panel = el('div', 'estimate-explanation');
    const needsReview = Boolean(state.preview.review?.length);
    core.update(needsReview ? 'Review suggested' : symbolic?.bound || 'Static bound unavailable');
    panel.append(el('h4', '', needsReview ? 'Review suggested'
      : symbolic ? 'Conditional upper bound · ' + symbolic.bound : 'Static bound unavailable'));
    if (symbolic && !needsReview) {
      for (const assumption of symbolic.assumptions || []) panel.append(el('p', '', assumption));
      for (const [symbol, input] of Object.entries(symbolic.inputs)) panel.append(el('p', '', symbol + ' = ' + input));
      panel.append(el('p', '', symbolic.conditions));
      panel.append(costBreakdown(symbolic));
      appendWalkthrough(panel, symbolic, source.value);
    }
    appendReview(panel, state.preview.review);
    for (const step of (symbolic?.steps || evidence).slice(0, 8)) {
      const line = el('div', 'static-step');
      line.append(button('Line ' + step.line, () => openSourcePreview(step.line), 'ghost line-link'),
        el('span', '', step.detail || step.label));
      panel.append(line);
    }
    panel.append(button('Run full analysis', () => analyze()),
      button('Optimizations (' + state.preview.findings.length + ')', () => {
        state.tab = 'findings';
        renderDetails();
        $('tab-findings').focus();
      }));
    target.replaceChildren(panel);
    return;
  }
  if (!report) {
    core.update();
    const placeholder = el('div', 'result-placeholder');
    placeholder.append(el('span', '', '◈'), el('b', '', state.busy ? 'Analyzing Python' : 'Ready to analyze'),
      el('p', '', state.busy ? 'Running CodeBERT and the static analysis pipeline.' : 'The selected model will score all seven categories here.'));
    target.replaceChildren(placeholder);
    return;
  }
  const result = report.result;
  const automatic = state.mode === 'auto';
  const adapted = automatic && result.classroom;
  const model = automatic ? autoModel(result) : result.models[state.mode];
  const lowScore = model.score < .55 || model.gap < .15 || (automatic && !adapted && result.ensemble?.review);
  const structuralReview = Boolean(result.review?.length);
  const conditional = automatic && result.decision.kind === 'conditional';
  if (automatic) $('model-tag').textContent = adapted ? 'CLASSROOM MODEL' : (model.route || 'Hybrid model').toUpperCase();
  const lead = el('div', 'score-hero');
  const title = el('div');
  title.append(el('div', 'big-o', model.label), el('div', 'score-name', model.name));
  if (conditional) {
    $('model-tag').textContent = 'INPUT ASSUMPTIONS';
    title.replaceChildren(el('div', 'big-o', result.symbolic.bound),
      el('div', 'score-name', 'Conditional upper bound · Model candidate ' + model.label));
  } else if (automatic && result.decision.kind === 'review') {
    $('model-tag').textContent = 'REVIEW SUGGESTED';
    title.replaceChildren(el('div', 'big-o', 'Review suggested'),
      el('div', 'score-name', 'Model candidate · ' + model.label));
  }
  const stat = el('div', 'score-stat', percent(model.score));
  stat.hidden = Boolean(conditional);
  stat.style.setProperty('--vote', percent(model.score));
  stat.append(el('small', '', adapted ? 'Neighbor vote share' : 'Top class score'));
  lead.append(title, stat);
  const controls = el('div', 'model-control');
  const choices = el('div', 'segmented');
  choices.setAttribute('aria-label', 'Prediction branch');
  for (const [key, name] of Object.entries({auto:'Auto', ...MODES})) {
    const choice = button(name, () => {
      selectMode(key);
      $('prediction-body').querySelector('[data-mode="' + key + '"]').focus();
    }, '');
    choice.dataset.mode = key;
    choice.setAttribute('aria-pressed', String(state.mode === key));
    choices.append(choice);
  }
  controls.append(el('span', '', 'Class scores'), choices);
  const rows = el('div', 'probabilities');
  (adapted ? model.labels : result.labels).forEach((label, index) => rows.append(scoreBar(label, model.probabilities[index], model.index === index)));
  const results = el('div', 'result-summary');
  const scores = el('section', 'result-scores');
  scores.setAttribute('aria-label', 'Model scores');
  scores.append(controls, rows);
  results.append(lead);
  target.replaceChildren(results, scores);
  if (automatic && result.contest_evidence && !structuralReview && !conditional) {
    const evidence = result.contest_evidence;
    title.replaceChildren(el('div', 'big-o', evidence.label), el('div', 'score-name', 'Static contest estimate'));
    stat.hidden = true;
    controls.firstChild.textContent = 'Original model scores';
    results.append(el('p', 'score-reference', evidence.reason));
  }
  core.update(title.firstChild.textContent);

  if (automatic) scores.append(el('p', 'score-reference', adapted
    ? 'Closest training pattern · ' + model.family + '. Votes measure similarity among classroom examples.'
    : 'Auto used the ' + (model.route || 'hybrid model').toLowerCase() + ' for this snippet.'));
  if (result.ensemble) {
    const e = result.ensemble;
    const note = el('details', 'static-detail');
    note.append(el('summary', '', 'Ensemble · ' + e.label + (e.review === undefined ? '' : e.review ? ' · Review suggested' : ' · Above review threshold')),
      el('p', '', 'Average class score ' + percent(e.score) + '. ' + e.agreement + ' of 3 branches chose this class.' +
        (e.threshold === undefined ? '' : ' Review threshold ' + percent(e.threshold, 2) + '.')),
      link('Explore accuracy and coverage →', '#models'));
    scores.append(note);
  }
  if (result.symbolic && !structuralReview && !conditional) {
    const staticReadout = el('div', 'static-readout');
    const text = el('div');
    text.append(el('span', '', 'Static upper bound'), el('small', '', 'Recognized patterns · see AST evidence'));
    staticReadout.append(text, el('strong', '', result.symbolic.bound));
    results.append(staticReadout);
  }
  const explanation = explainEstimate(structuralReview ? null : result.symbolic,
    automatic && result.contest_evidence ? result.contest : model);
  const reasoning = el('details', 'result-reasoning');
  const heading = explanation.querySelector('h4');
  reasoning.append(el('summary', '', heading.textContent), explanation);
  heading.remove();
  results.append(reasoning);
  if (result.symbolic && !structuralReview) results.append(costBreakdown(result.symbolic));
  if (result.symbolic && !structuralReview) appendWalkthrough(results, result.symbolic, report.code);
  if (structuralReview) {
    const panel = el('div', 'estimate-explanation');
    appendReview(panel, result.review);
    lead.after(panel);
  }
  if (result.token_ast) scores.append(el('p', 'score-reference', 'Token + AST model · ' + result.token_ast));
  if (report.sample) {
    const reference = el('p', 'score-reference');
    reference.append(el('span', '', 'Worked example'), el('strong', '', report.sample.cost));
    results.append(reference);
  }
  if (lowScore && !(automatic && result.contest_evidence)) {
    const ensembleNote = automatic && !adapted && result.ensemble?.review
      ? ' The ensemble’s top score is ' + percent(result.ensemble.score) + ', below its review threshold.'
      : '';
    const warning = el('p', 'score-warning', 'Low model certainty.' + ensembleNote + ' Review the analysis evidence.');
    warning.setAttribute('role', 'note');
    results.insertBefore(warning, lead.nextSibling);
  }
  if (result.trace) reasoning.after(analysisFilm(result.trace, title.firstChild.textContent, autoplay));
  if (model.label === 'NP-hard*') scores.append(el('p', 'score-warning', 'NP-hard* names a benchmark category. It does not prove hardness.'));
}

function appendReview(panel, reasons) {
  for (const issue of reasons || []) {
    const row = el('div', 'static-step');
    row.append(button('Line ' + issue.line, () => openSourcePreview(issue.line), 'ghost line-link'), el('span', '', issue.detail));
    panel.append(row);
  }
}

function autoModel(result) {
  const model = result.classroom || result.contest || result.models.hybrid;
  return result.contest_evidence && !result.review?.length ? {...model, label: result.contest_evidence.label} : model;
}

function autoEstimate(result) {
  return {...autoModel(result), label: result.decision.label};
}

function appendWalkthrough(anchor, estimate, code, after = false) {
  const scene = estimate.pair_scene
    ? buildAnalysisScene(estimate.pair_scene, highlightSceneLine, jumpToLine, code)
    : estimate.binary_scene ? buildBinaryScene(estimate.binary_scene, highlightSceneLine, jumpToLine, code) : null;
  if (scene) {
    if (after) anchor.after(scene);
    else anchor.append(scene);
  }
}

function highlightSceneLine(line) {
  const previous = $('line-numbers').querySelector('.scene-line');
  if (previous) previous.classList.remove('scene-line');
  const number = $('line-numbers').children[line - 1];
  if (number) number.classList.add('scene-line');
  const highlight = $('highlight').querySelector('.scene-line');
  if (highlight) highlight.classList.remove('scene-line');
  const code = $('highlight').children[line - 1];
  if (code) code.classList.add('scene-line');
}

function costBreakdown(estimate) {
  const panel = el('section', 'cost-breakdown');
  const space = estimate.space;
  if (space) {
    const metrics = el('dl', 'space-metrics');
    for (const [name, bound] of [['Output space', space.output], ['Auxiliary space', space.auxiliary]]) {
      const metric = el('div');
      metric.append(el('dt', '', name), el('dd', '', bound));
      metrics.append(metric);
    }
    panel.append(metrics);
  } else {
    panel.append(el('p', 'muted', 'Space bound unavailable for this snippet.'));
  }
  const work = el('details', 'result-reasoning work-breakdown');
  work.append(el('summary', '', 'Where the work happens'));
  if (estimate.work?.length) {
    const rows = el('ul', 'work-stages');
    for (const stage of estimate.work) {
      const row = el('li');
      row.append(button('Line ' + stage.line, () => openSourcePreview(stage.line), 'ghost line-link'),
        el('span', '', stage.detail), el('strong', '', stage.kind + ' · ' + stage.bound));
      rows.append(row);
    }
    work.open = true;
    work.append(rows);
  } else {
    work.append(el('p', 'muted', 'The recognized work is constant under the stated assumptions.'));
  }
  if (space) work.append(el('p', 'muted', space.conditions));
  panel.append(work);
  return panel;
}

function explainEstimate(estimate, model) {
  const panel = el('section', 'estimate-explanation');
  if (!estimate) {
    panel.append(el('h4', '', 'Static derivation unavailable'),
      el('p', '', 'The static analyzer could not derive a bound for this snippet. Inspect the observed patterns under AST evidence.'));
    return panel;
  }
  const normalize = bound => bound.replace(/\s/g, '').replace(/n·logn/g, 'nlogn');
  const same = normalize(estimate.bound) === normalize(model.label);
  const dimensions = Object.entries(estimate.inputs);
  panel.append(el('h4', '', same ? 'Both estimates show ' + model.label : 'Why the estimates differ'),
    el('p', '', same ? 'The model class and the conditional static bound have the same form.'
      : 'The model predicts ' + model.label + ' from patterns learned during training. The static analyzer derives ' +
      estimate.bound + ' from the operations below. Model scores do not measure the strength of that derivation.'));
  if (dimensions.length) panel.append(el('p', '', dimensions.map(([symbol, input]) => symbol + ' = ' + input).join(' · ')));
  if (dimensions.length > 1) panel.append(el('p', '', 'This bound uses independent input sizes.'));
  for (const assumption of estimate.assumptions || []) panel.append(el('p', '', assumption));
  const evidence = el('ul', 'estimate-steps');
  for (const step of estimate.steps) {
    const row = el('li', 'static-step');
    row.append(button('Line ' + step.line, () => openSourcePreview(step.line), 'ghost line-link'), el('span', '', step.detail));
    evidence.append(row);
  }
  if (estimate.steps.length) panel.append(evidence);
  panel.append(el('small', '', estimate.conditions));
  return panel;
}

function membershipCalculator() {
  const panel = el('details', 'static-detail membership-calculator');
  panel.append(el('summary', '', 'What if I build a set?'));
  const inputs = el('div', 'calculator-inputs');
  const fields = [['List entries', '1000'], ['Membership queries', '100']].map(([title, initial]) => {
    const label = el('label', '', title);
    const field = el('input');
    Object.assign(field, {type: 'number', min: '0', max: '1000000', step: '1', value: initial});
    label.append(field);
    inputs.append(label);
    return field;
  });
  const output = el('p');
  output.setAttribute('aria-live', 'polite');
  function update() {
    if (fields.some(field => !field.value || !field.validity.valid)) {
      output.textContent = 'Enter whole numbers from 0 to 1,000,000.';
      return;
    }
    const [entries, queries] = fields.map(field => field.valueAsNumber);
    output.textContent = 'List · up to ' + count(entries * queries) + ' element checks. ' +
      'Set · ' + count(entries) + ' build inputs + ' + count(queries) + ' lookups, up to ' +
      count(entries) + ' extra stored entries.';
  }
  fields.forEach(field => field.addEventListener('input', update));
  update();
  panel.append(inputs, output, el('small', '', 'The list estimate assumes every lookup scans the whole list. The set is built once for unchanged data and assumes hashable values, equivalent membership behavior, and average constant-time lookup. These counts describe different operations and do not predict elapsed time.'));
  return panel;
}

function renderFindings(panel, result) {
  const grid = el('div', 'finding-grid');
  if (!result.findings.length) {
    panel.append(el('p', 'muted', 'No optimization rules matched this snippet. Rules look for specific patterns such as repeated list membership, sorting inside loops, and list-based queues.'),
      button('Try repeated membership', () => {
        replaceSource(EXAMPLES[0].code, EXAMPLES[0].file, EXAMPLES[0]);
        analyze('preview');
      }));
    return;
  }
  for (const item of result.findings) {
    const card = el('article', 'finding');
    card.append(button('Line ' + item.line, () => openSourcePreview(item.line), 'ghost line-link'), el('h4', '', item.title),
      el('div', 'before-after', item.before + ' → ' + item.after), el('p', '', item.action));
    for (const [label, text] of [['Conditions', item.condition], ['Trade-off', item.tradeoff]]) {
      const detail = el('p');
      detail.append(el('b', '', label + '. '), text);
      card.append(detail);
    }
    if (item.title === 'Index repeated membership lookups') card.append(membershipCalculator());
    grid.append(card);
  }
  panel.append(grid);
}

function renderDetails() {
  const panel = $('detail-panel');
  for (const tab of $('detail-tabs').querySelectorAll('button')) {
    const selected = tab.dataset.tab === state.tab;
    tab.setAttribute('aria-selected', String(selected));
    tab.tabIndex = selected ? 0 : -1;
  }
  panel.setAttribute('aria-labelledby', 'tab-' + state.tab);
  panel.replaceChildren();
  const result = state.report?.result || state.preview;
  const sample = state.sample;
  if (!result || (!state.report && !['evidence', 'findings'].includes(state.tab))) {
    panel.append(el('p', 'muted', state.preview ? 'Run full analysis to inspect model details here.' : 'Run an analysis to inspect the result.'));
    return;
  }
  if (state.tab === 'evidence') {
    if (sample) panel.append(el('p', 'example-note', 'Worked example · ' + sample.cost + '. ' + sample.note));
    if (result.symbolic) {
      const estimate = result.symbolic;
      const mappings = Object.entries(estimate.inputs).map(([symbol, input]) => symbol + ' = ' + input);
      const derivation = el('details', 'static-detail');
      derivation.append(el('summary', '', 'Static bound ' + estimate.bound + (mappings.length ? ' · ' + mappings.join(', ') : '')),
        el('p', '', estimate.conditions));
      for (const step of estimate.steps) {
        const row = el('div', 'static-step');
        row.append(button('Line ' + step.line, () => openSourcePreview(step.line), 'ghost line-link'), el('span', '', step.detail));
        derivation.append(row);
      }
      panel.append(derivation);
    }
    if (!result.evidence.length) panel.append(el('p', 'muted', 'No loops, recursion or collection operations matched the evidence catalogue.'));
    const list = el('div', 'evidence-list');
    for (const item of result.evidence) {
      const row = button('', () => openSourcePreview(item.line), 'evidence-item');
      row.dataset.line = item.line;
      row.setAttribute('aria-pressed', String(item.line === state.line));
      const summary = el('span');
      summary.append(el('b', '', item.title), el('small', '', item.detail));
      row.append(el('span', 'line-link', 'Line ' + item.line), summary, el('span', 'tag violet', item.kind));
      list.append(row);
    }
    panel.append(list);
  }
  if (state.tab === 'findings') renderFindings(panel, result);
  if (state.tab === 'models') {
    const grid = el('div', 'branch-grid');
    for (const [key, label] of Object.entries(MODES)) {
      const model = result.models[key];
      const card = el('article', 'branch');
      card.append(el('h4', '', label), el('strong', '', model.label),
        el('p', '', percent(model.score) + ' top class score · ' + percent(model.gap) + ' gap to runner-up'),
        button('View scores', () => {
          selectMode(key);
          $('prediction-card').scrollIntoView({ block: 'nearest' });
          $('prediction-body').querySelector('[data-mode="' + key + '"]').focus();
        }));
      grid.append(card);
    }
    panel.append(grid);
  }
  if (state.tab === 'features') {
    panel.append(el('p', 'muted', result.schema + ' · Raw counts shown below. The classifier uses log(1 + count) and training-set standardization.'));
    const vector = el('dl', 'features');
    for (const [name, value] of Object.entries(result.features)) {
      const row = el('div');
      row.append(el('dt', '', name), el('dd', '', String(value)));
      vector.append(row);
    }
    panel.append(vector);
  }
}

function renderHistory() {
  $('history-panel').hidden = !state.history.length;
  const list = $('history-list');
  list.replaceChildren();
  for (const report of state.history) {
    const row = el('div', 'history-row');
    const detail = el('span');
    detail.append(el('b', '', report.name), ' · ' + autoEstimate(report.result).label + ' · ' + report.result.tokens + ' tokens');
    row.append(detail, button('Restore', () => replaceSource(report.code, report.name, report.sample, report)));
    list.append(row);
  }
}

function createResultsTour() {
  const tour = $('results-tour');
  const canvas = tour.querySelector('canvas');
  const chapters = tour.querySelector('.tour-chapters');
  const caption = tour.querySelector('figcaption');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let slides = [], frame, visible, layout;

  function growth(bound) {
    const label = bound?.replaceAll(' · ', ' ');
    const f = label === 'O(n² log n)' ? n => n*n*Math.log2(n)
      : CURVES.find(curve => curve.label === label)?.f;
    if (!f) return [];
    return Array.from({length:12}, (_, i) => f(i+1)/f(12));
  }

  function build(result) {
    tour.hidden = !result;
    chapters.replaceChildren();
    slides = [];
    delete tour.dataset.stage;
    if (!result) return;
    const estimate = result.review?.length ? null : result.symbolic;
    const space = estimate?.space;
    const work = estimate?.work?.filter(item => item.kind === 'Time') || [];
    const time = estimate?.bound || autoEstimate(result).label;
    function chapter(title, summary, series, legend) {
      const block = el('section');
      block.append(el('h3', '', title), el('strong', '', summary));
      chapters.append(block);
      slides.push({title, block, series, legend});
      return block;
    }
    function note(block, text) {
      if (text) block.append(el('p', 'muted', text));
    }
    const equalInputs = time === 'O(n · m)';
    const curve = growth(equalInputs ? 'O(n²)' : time);
    const timing = chapter('Time complexity', time, [curve], curve.length
      ? (equalInputs ? 'Relative growth · n = m = 1–12' : 'Relative growth · n = 1–12') : 'No single-variable curve');
    note(timing, estimate ? estimate.conditions : 'Automatic estimate · ' + result.decision.label);
    for (const assumption of estimate?.assumptions || []) note(timing, assumption);
    const memory = [growth(space?.output), growth(space?.auxiliary)];
    const storage = chapter('Space complexity', space ? 'Output ' + space.output + ' · Auxiliary ' + space.auxiliary
      : 'Space bound unavailable', memory, memory.some(row => row.length)
      ? 'Mint output · violet auxiliary · each scaled to its peak' : 'No single-variable curve');
    note(storage, space?.conditions);
    function markers(items) {
      const count = Math.min(12, items.length);
      const start = Math.floor((12-count)/2);
      return [Array.from({length:12}, (_, i) => i >= start && i < start + count ? .48 : 0)];
    }
    function line(block, item, text) {
      const row = el('div', 'tour-line');
      row.append(button('Line ' + item.line, () => openSourcePreview(item.line), 'ghost line-link'), el('span','',text));
      block.append(row);
    }
    const costs = chapter('Bottlenecks', work.length ? 'Time by operation' : 'No line-level time bound',
      markers(work), work.length ? 'One column per operation · first 12' : 'No operations mapped');
    for (const item of work) line(costs, item, item.detail + ' · ' + item.bound);
    const fixes = result.findings;
    const ideas = chapter('Optimizations', fixes.length ? 'Suggested changes' : 'No optimization rules matched',
      markers(fixes), fixes.length ? 'One column per suggestion · first 12' : 'No suggestions mapped');
    for (const item of fixes) {
      line(ideas, item, item.title);
      note(ideas, item.before + ' → ' + item.after + '. ' + item.action);
      note(ideas, item.condition);
      note(ideas, item.tradeoff);
    }
    schedule();
  }

  function draw() {
    frame = null;
    if (!visible || !slides.length || document.hidden || !canvas.offsetWidth) return;
    layout ||= canvasContext(canvas);
    if (!layout) return;
    const {ctx,width,height} = layout;
    const centers = slides.map(({block}) => {
      const rect = block.getBoundingClientRect();
      return rect.top + rect.height/2;
    });
    const focus = innerWidth <= 660 ? Math.max(innerHeight * .6, 270) : innerHeight * .52;
    let index = 0;
    while (index < slides.length-1 && centers[index+1] <= focus) index++;
    const next = Math.min(index+1, slides.length-1);
    const t = next === index ? 0 : Math.max(0,(focus-centers[index])/(centers[next]-centers[index]));
    const mix = reduced.matches ? Math.round(t) : t*t*(3-2*t);
    const active = mix < .5 ? index : next;
    if (tour.dataset.stage !== String(active) || caption.textContent !== slides[active].legend) {
      tour.dataset.stage = active;
      caption.textContent = slides[active].legend;
      tour.querySelector('h3').textContent = slides[active].title;
      slides.forEach(({block}, i) => block.classList.toggle('current', i === active));
    }
    ctx.clearRect(0,0,width,height);
    const unit = Math.min(width/16,height/9);
    const angle = -.32 + .19*(index+mix);
    const cos = Math.cos(angle), sin = Math.sin(angle);
    function project(x,y,z) {
      return [width/2 + unit*(x*cos-z*sin), height*.72 + unit*((z*cos+x*sin)*.48-y)];
    }
    function face(points, color) {
      ctx.beginPath();
      for (const p of points) ctx.lineTo(...project(...p));
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
      ctx.strokeStyle = '#b2ddff33';
      ctx.stroke();
    }
    const tones = [191,158,26,267];
    for (let row = 0; row < 2; row++) {
      for (let i = 0; i < 12; i++) {
        const column = sin > 0 ? i : 11-i;
        const x = column - 5.9;
        const z = row*1.7 - 1.2;
        const value = stage => slides[stage].series[row]?.[column] || 0;
        const h = 4.5*((1-mix)*value(index)+mix*value(next));
        const hue = row ? 258 : tones[index]*(1-mix)+tones[next]*mix;
        const side = sin > 0 ? x+.8 : x;
        if (h) {
          face([[side,0,z],[side,h,z],[side,h,z+.8],[side,0,z+.8]], `hsl(${hue} 60% 35%)`);
          face([[x,0,z+.8],[x,h,z+.8],[x+.8,h,z+.8],[x+.8,0,z+.8]], `hsl(${hue} 74% 51%)`);
        }
        face([[x,h,z],[x+.8,h,z],[x+.8,h,z+.8],[x,h,z+.8]], h ? `hsl(${hue} 93% 78%)` : '#233551');
      }
    }
  }
  function schedule() {
    if (visible && frame == null) frame = requestAnimationFrame(draw);
  }
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    schedule();
  }).observe(tour);
  new ResizeObserver(() => { layout = null; schedule(); }).observe(canvas);
  window.addEventListener('scroll', schedule, {passive:true});
  document.addEventListener('visibilitychange', schedule);
  reduced.addEventListener('change', schedule);
  return build;
}
const renderTour = createResultsTour();

function renderReport(autoplay = false) {
  const snapshot = state.report;
  renderTour(snapshot?.result);
  $('copy-report').disabled = !snapshot;
  $('export-report').disabled = !snapshot;
  $('details-summary').textContent = snapshot
    ? snapshot.result.tokens + ' / 512 tokens · ' + snapshot.result.latency_ms + ' ms · Evidence ' + snapshot.result.evidence.length + ' · Rules ' + snapshot.result.findings.length
    : state.preview ? 'Quick check · Optimization rules matched: ' + state.preview.findings.length
      : 'Inspect evidence and compare the three model branches.';
  renderPrediction(autoplay);
  renderResultsBar();
  renderDetails();
  renderHistory();
}

function markdown(report) {
  const { result } = report;
  const lines = ['# ComplexityLens analysis', '', '- File: ' + report.name, '- Generated: ' + report.date,
    '- CodeBERT tokens: ' + result.tokens + ' / ' + result.token_limit, '- Analysis time: ' + result.latency_ms + ' ms',
    '', '## Branch predictions', '', '| Model | Top class | Score |', '| --- | --- | ---: |'];
  for (const [mode, model] of Object.entries(result.models)) lines.push('| ' + MODES[mode] + ' | ' + model.label + ' | ' + percent(model.score) + ' |');
  lines.push('', '## Class scores', '', '| Class | Hybrid | CodeBERT | AST only |', '| --- | ---: | ---: | ---: |');
  result.labels.forEach((label, index) => lines.push('| ' + label + ' | ' + ['hybrid', 'codebert', 'ast'].map(mode => percent(result.models[mode].probabilities[index])).join(' | ') + ' |'));
  if (report.sample) lines.push('', '## Worked example', '', report.sample.cost + '. ' + report.sample.note);
  if (result.token_ast) lines.push('', 'Token + AST model estimate: ' + result.token_ast);
  lines.push('', 'Automatic estimate: ' + autoEstimate(result).label + ' (' + (result.classroom ? 'classroom neighbor vote' : result.contest?.route || 'hybrid fallback') + ')');
  if (result.ensemble) {
    const e = result.ensemble;
    lines.push('', '## Ensemble', '', e.label + ' · score ' + percent(e.score) + ' · agreement ' + e.agreement + '/3.');
    if (e.threshold !== undefined) lines.push('Threshold ' + percent(e.threshold) + '. ' + (e.review ? 'Review suggested.' : 'Above review threshold.'));
  }
  if (result.symbolic) {
    const estimate = result.symbolic;
    lines.push('', '## Static upper bound', '', estimate.bound, '', estimate.conditions);
    for (const [symbol, input] of Object.entries(estimate.inputs)) lines.push('- ' + symbol + ' = ' + input);
    for (const assumption of estimate.assumptions || []) lines.push('- ' + assumption);
    for (const step of estimate.steps) lines.push('- Line ' + step.line + '. ' + step.detail);
    if (estimate.space) {
      lines.push('', '## Space', '', '- Output space · ' + estimate.space.output,
        '- Auxiliary space · ' + estimate.space.auxiliary, '', estimate.space.conditions);
    }
    if (estimate.work?.length) {
      lines.push('', '## Where the work happens', '');
      for (const stage of estimate.work) lines.push('- Line ' + stage.line + ' · ' + stage.detail +
        ' · ' + stage.kind + ' ' + stage.bound);
    }
  }
  lines.push('', '## AST evidence', '');
  for (const item of result.evidence) lines.push('- Line ' + item.line + ' — ' + item.title + '. ' + item.detail);
  if (!result.evidence.length) lines.push('No patterns matched.');
  lines.push('', '## Optimization opportunities', '');
  for (const item of result.findings) lines.push('- Line ' + item.line + ' — **' + item.title + '** (' + item.before + ' → ' + item.after + '). ' +
    item.action + ' Conditions: ' + item.condition + ' Trade-off: ' + item.tradeoff);
  if (!result.findings.length) lines.push('No optimization rules matched.');
  lines.push('', '## AST features', '', '| Feature | Count |', '| --- | ---: |');
  Object.entries(result.features).forEach(([name, value]) => lines.push('| ' + name + ' | ' + value + ' |'));
  lines.push('', '## Interpretation', '', ...result.warnings.map(message => '- ' + message), '');
  for (const issue of result.review || []) lines.push('- Line ' + issue.line + ' · ' + issue.detail);
  return lines.join('\n');
}

let toastTimer;
function toast(message) {
  clearTimeout(toastTimer);
  $('toast').textContent = message;
  $('toast').hidden = false;
  toastTimer = setTimeout(() => { $('toast').hidden = true; }, 2700);
}

function download(name, value, mime) {
  const url = URL.createObjectURL(new Blob([value], { type: mime }));
  const anchor = link('', url);
  anchor.download = name;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const libraryMotionPreference = matchMedia('(prefers-reduced-motion: reduce)');
const exampleCards = new Map();
let outlineButtons = [];
let libraryMotionPromise;
let libraryMotionController;
let libraryMotionPage;
let libraryMotionRevision = 0;
const libraryEffects = new Set();

function loadLibraryMotion() {
  return libraryMotionPromise ||= import('/library-motion.js').catch(() => null);
}

function playLibraryEntrance(motion, nodes) {
  nodes.slice(0, 8).forEach((node, index) => {
    const effect = motion.animate(node, {opacity:[0, 1], translate:['0 6px','0 0']}, {
      duration:.18, delay:index * .018, ease:[.2,.7,.3,1]
    });
    libraryEffects.add(effect);
    const release = () => libraryEffects.delete(effect);
    Promise.resolve(effect).then(release, release);
  });
}

async function syncLibraryMotion() {
  const revision = ++libraryMotionRevision;
  libraryMotionController?.destroy();
  libraryMotionController = null;
  for (const effect of libraryEffects) effect.cancel();
  libraryEffects.clear();
  const page = state.page;
  const entering = libraryMotionPage !== page;
  libraryMotionPage = page;
  const list = page === 'examples' ? $('example-grid') : page === 'functions' ? $('outline-list') : null;
  if (!list || document.hidden || libraryMotionPreference.matches) return;
  const motion = await loadLibraryMotion();
  if (!motion || revision !== libraryMotionRevision) return;
  libraryMotionController = motion.autoAnimate(list, {duration:180, easing:'cubic-bezier(.2,.7,.3,1)', animations:{remove:false}});
  if (page === 'examples' && entering) playLibraryEntrance(motion, [...list.children]);
}

libraryMotionPreference.addEventListener('change', syncLibraryMotion);
document.addEventListener('visibilitychange', syncLibraryMotion);

function updateLibraryList(list, items) {
  const keep = new Set(items);
  for (const node of [...list.children]) if (!keep.has(node)) node.remove();
  items.forEach((node, index) => {
    if (list.children[index] !== node) list.insertBefore(node, list.children[index] || null);
  });
}
function renderExamples() {
  const filters = $('example-filters');
  filters.replaceChildren();
  for (const label of ['All examples', 'Control flow', 'Collections', 'Recursion']) {
    const filter = button(label, () => {
      state.filter = label;
      renderExamples();
      $('example-filters').querySelector('[aria-pressed="true"]').focus();
    }, 'button');
    filter.setAttribute('aria-pressed', String(state.filter === label));
    filters.append(filter);
  }
  const grid = $('example-grid');
  const cards = EXAMPLES.filter(item => state.filter === 'All examples' || item.group === state.filter).map(sample => {
    if (exampleCards.has(sample.id)) return exampleCards.get(sample.id);
    const card = el('article', 'card example-card');
    const heading = el('div', 'example-top');
    heading.append(el('span', '', sample.group), el('span', 'tag violet', sample.cost));
    card.append(heading, el('h3', '', sample.name), el('p', '', sample.note),
      el('code', 'example-code', sample.code.split('\n')[0]), link('Open in analyzer →', '#example-' + sample.id, 'button button-small'));
    exampleCards.set(sample.id, card);
    return card;
  });
  updateLibraryList(grid, cards);
}

function canvasContext(canvas) {
  const { width, height } = canvas.getBoundingClientRect();
  if (width <= 0 || height <= 0) return null;
  const ratio = Math.min(devicePixelRatio || 1, 2);
  const pixels = Math.round(width * ratio);
  const rows = Math.round(height * ratio);
  if (canvas.width !== pixels) canvas.width = pixels;
  if (canvas.height !== rows) canvas.height = rows;
  const ctx = canvas.getContext('2d');
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { ctx, width, height };
}

function createCore() {
  const button = $('complexity-core');
  const canvas = $('hero-art');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let layout, frame, lastTime, visible = false;
  let angle = .32, tilt = .22, heading = .32, pitch = .22;
  let spread = 0, hue = 190, targetHue = 190;

  function paint() {
    const {ctx, width, height} = layout;
    const radius = Math.min(width * .24, height * .36);
    ctx.clearRect(0, 0, width, height);
    ctx.save();
    ctx.translate(width / 2, height / 2);
    ctx.scale(radius, radius);
    const halo = ctx.createRadialGradient(0, 0, 0, 0, 0, 1.7);
    halo.addColorStop(0, `hsla(${hue},95%,60%,.48)`);
    halo.addColorStop(1, 'transparent');
    ctx.fillStyle = halo;
    ctx.fillRect(-2,-2,4,4);
    for (const slope of [-.35, .35]) {
      ctx.beginPath();
      ctx.ellipse(0, 0, 1.85, .56, slope, 0, 2 * Math.PI);
      ctx.lineWidth = .016;
      ctx.strokeStyle = `hsla(${hue},95%,80%,.42)`;
      ctx.stroke();
    }

    // Project two staggered rings and their tips, then draw back to front.
    function point(a, y, r) {
      const x = r * Math.cos(a + angle);
      const z = r * Math.sin(a + angle);
      const depth = z * Math.cos(tilt) + y * Math.sin(tilt);
      const scale = 5 / (5 - depth);
      return [x * scale, (y * Math.cos(tilt) - z * Math.sin(tilt)) * scale, depth];
    }
    const faces = [];
    function face(a, b, c) {
      faces.push({vertices:[a,b,c], depth:(a[2]+b[2]+c[2])/3});
    }
    const step = Math.PI / 3;
    for (let i = 0; i < 6; i++) {
      const a = i * step;
      for (const side of [-1, 1]) {
        const offset = side === 1 ? step / 2 : 0;
        const left = point(a + offset, side * .32, .84);
        const right = point(a + offset + step, side * .32, .84);
        face(left, right, point(0, side * 1.12, 0));
        face(left, right, point(a + offset + step / 2, -side * .32, .84));
      }
    }
    ctx.lineJoin = 'round';
    ctx.lineWidth = .019;
    ctx.strokeStyle = '#dcffffb0';
    for (const {vertices, depth} of faces.sort((a,b) => a.depth - b.depth)) {
      const [a,b,c] = vertices;
      const dx = spread * (a[0]+b[0]+c[0])/3;
      const dy = spread * (a[1]+b[1]+c[1])/3;
      const light = 48 + 24 * depth - 20 * a[1];
      ctx.fillStyle = `hsla(${hue + 32 + 38 * b[0]},95%,${light}%,.73)`;
      ctx.beginPath();
      for (const [x,y] of vertices) ctx.lineTo(x + dx, y + dy);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    ctx.restore();
  }

  function tick(time) {
    frame = null;
    const dt = Math.min(.05, (time - lastTime) / 1000);
    lastTime = time;
    const blend = reduced.matches ? 1 : 1 - Math.exp(-12 * dt);
    if (state.busy && !reduced.matches) heading += dt * 2;
    const expansion = state.busy || button.matches('[aria-pressed=true]') ? .36 : 0;
    angle += (heading - angle) * blend;
    tilt += (pitch - tilt) * blend;
    spread += (expansion - spread) * blend;
    hue += (targetHue - hue) * blend;
    paint();
    const moving = Math.abs(angle-heading) + Math.abs(tilt-pitch) +
      Math.abs(expansion-spread) + Math.abs(targetHue-hue)/100;
    if (!reduced.matches && (state.busy || moving > .001)) frame = requestAnimationFrame(tick);
  }

  function wake() {
    if (visible && layout && !document.hidden && frame == null) {
      lastTime = performance.now();
      frame = requestAnimationFrame(tick);
    }
  }
  function resize() {
    layout = canvasContext(canvas);
    wake();
  }
  function visibility() {
    cancelAnimationFrame(frame);
    frame = null;
    wake();
  }
  new ResizeObserver(resize).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    visibility();
  }).observe(canvas);
  document.addEventListener('visibilitychange', visibility);
  reduced.addEventListener('change', wake);
  button.onpointermove = event => {
    if (reduced.matches) return;
    const rect = button.getBoundingClientRect();
    heading = .32 + ((event.clientX - rect.left) / rect.width - .5) * 3;
    pitch = .22 + ((event.clientY - rect.top) / rect.height - .5);
    wake();
  };
  button.onpointerleave = () => {
    heading = .32;
    pitch = .22;
    wake();
  };
  button.onclick = () => {
    button.setAttribute('aria-pressed', button.getAttribute('aria-pressed') !== 'true');
    wake();
  };
  function update(label = '') {
    const complexity = CURVES.findIndex(curve => curve.label === label);
    targetHue = complexity < 0 ? 190 : 135 + complexity * 29;
    button.title = 'Complexity Core · ' + (state.busy ? 'Analyzing…' : label || 'Ready') +
      ' · Click to toggle exploded view';
    wake();
  }
  return {update};
}
const core = createCore();


const CURVES = [
  { label: 'O(1)', name: 'Array access', light: '#e2e8f7', color: '#756491', f: () => 1 },
  { label: 'O(log n)', name: 'Binary search', light: '#54efbf', color: '#1d907d', f: n => Math.log2(n) },
  { label: 'O(n)', name: 'Linear search', light: '#54caff', color: '#2385be', f: n => n },
  { label: 'O(n log n)', name: 'Merge sort', light: '#b59aff', color: '#7951cc', f: n => n * Math.log2(n) },
  { label: 'O(n²)', name: 'Selection sort', light: '#ff84b6', color: '#b53b83', f: n => n ** 2 },
  { label: 'O(n³)', name: 'Naive matrix multiply', light: '#ffbd61', color: '#c16b30', f: n => n ** 3 },
  { label: 'O(2ⁿ)', name: 'Subset enumeration', light: '#ff735f', color: '#b53b4d', f: n => 2 ** n },
];
const selectedCurves = new Set([1, 2, 3, 4]);

function setupAnalysisTooltips() {
  const tip = el('div', 'analysis-tooltip');
  tip.id = 'analysis-tooltip';
  tip.setAttribute('role', 'tooltip');
  tip.hidden = true;
  document.body.append(tip);
  let current, timer;
  function hide() {
    clearTimeout(timer);
    current?.removeAttribute('aria-describedby');
    current = null;
    tip.hidden = true;
  }
  function show(control) {
    hide();
    current = control;
    tip.textContent = control.dataset.tooltip;
    tip.hidden = false;
    control.setAttribute('aria-describedby', tip.id);
    const bounds = control.getBoundingClientRect();
    const x = Math.min(Math.max(8, bounds.left), innerWidth - tip.offsetWidth - 8);
    const below = bounds.bottom + 6;
    const y = below + tip.offsetHeight <= innerHeight - 8 ? below : bounds.top - tip.offsetHeight - 6;
    tip.style.left = x + 'px';
    tip.style.top = Math.max(8, y) + 'px';
  }
  for (const control of document.querySelectorAll('[data-tooltip]')) {
    control.addEventListener('pointerenter', event => {
      if (event.pointerType === 'touch') return;
      clearTimeout(timer);
      timer = setTimeout(() => show(control), 350);
    });
    control.addEventListener('pointerleave', () => {
      clearTimeout(timer);
      if (current === control && !control.matches(':focus-visible')) timer = setTimeout(hide, 180);
    });
    control.addEventListener('focus', () => {
      if (control.matches(':focus-visible')) show(control);
    });
    control.addEventListener('blur', hide);
    control.addEventListener('click', hide);
  }
  tip.addEventListener('pointerenter', () => clearTimeout(timer));
  tip.addEventListener('pointerleave', () => {
    if (!current?.matches(':focus-visible')) hide();
  });
  window.addEventListener('scroll', hide, {passive:true});
  window.addEventListener('resize', hide);
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') hide();
  });
}
setupAnalysisTooltips();
function table(headers, rows, className = '') {
  const wrap = el('div', 'table-wrap ' + className);
  const tbl = el('table');
  const head = el('thead');
  const heading = el('tr');
  const number = /^[-+−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:e[-+]?\d+)?%?$/i;
  const numericColumns = headers.map((label, index) => index > 0 &&
    (label === 'Operation count' || (rows.length > 0 && rows.every(row => number.test(row[index])))));
  headers.forEach((label, index) => {
    const cell = el('th', '', label);
    cell.scope = 'col';
    if (numericColumns[index]) cell.classList.add('numeric-cell');
    heading.append(cell);
  });
  head.append(heading);
  const body = el('tbody');
  rows.forEach(values => {
    const row = el('tr');
    values.forEach((value, index) => {
      const cell = el(index === 0 ? 'th' : 'td', '', value);
      if (index === 0) cell.scope = 'row';
      if (numericColumns[index]) cell.classList.add('numeric-cell');
      row.append(cell);
    });
    body.append(row);
  });
  tbl.append(head, body);
  wrap.append(tbl);
  return wrap;
}

function createUniverse() {
  const canvas = $('universe');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const home = {yaw:.52, pitch:.46, zoom:1};
  const camera = {...home};
  const target = {...home};
  let layout, frame, last, drag;

  function schedule() {
    if (frame == null && !canvas.hidden && state.page === 'growth') {
      last = performance.now();
      frame = requestAnimationFrame(draw);
    }
  }

  function draw(time) {
    frame = null;
    if (!canvas.offsetWidth || document.hidden) return;
    layout ||= canvasContext(canvas);
    if (!layout) return;
    const blend = reduced.matches ? 1 : 1 - Math.exp(-18 * Math.min(.05, (time-last)/1000));
    last = time;
    let moving = false;
    for (const key of Object.keys(camera)) {
      camera[key] += (target[key]-camera[key])*blend;
      if (Math.abs(target[key]-camera[key]) > .0005) moving = true;
      else camera[key] = target[key];
    }
    if (moving) frame = requestAnimationFrame(draw);
    const {ctx,width,height} = layout;
    const curves = CURVES.filter((_,i) => selectedCurves.has(i));
    const n = Number($('growth-size').value);
    const maxPower = Math.max(1,...curves.map(c => Math.ceil(Math.log10(c.f(128)))));
    const scale = Math.min(width/15,height/9.5)*camera.zoom;
    const cos = Math.cos(camera.yaw), sin = Math.sin(camera.yaw);
    const tilt = Math.sin(camera.pitch), rise = Math.cos(camera.pitch);
    function project(x,y,z) {
      const depth = x*sin + z*cos;
      return [width/2 + scale*(x*cos-z*sin), height/2 + scale*(depth*tilt-(y-2.2)*rise)];
    }
    function path(points, color, weight = 1) {
      ctx.beginPath();
      for (const point of points) ctx.lineTo(...point);
      ctx.strokeStyle = color;
      ctx.lineWidth = weight;
      ctx.stroke();
    }
    ctx.clearRect(0,0,width,height);
    ctx.font = '11px Segoe UI';
    ctx.textAlign = 'center';
    ctx.fillStyle = '#adc8e5';
    const x = i => 10*(i-1)/127-5;
    for (let z = -3; z <= 3; z++) path([project(-5,0,z),project(5,0,z)],'#42648c80');
    for (const i of [1,16,32,48,64,80,96,112,128]) {
      path([project(x(i),0,-3),project(x(i),0,3)],'#42648c80');
      if (i === 1 || i%32 === 0) ctx.fillText(i,...project(x(i),-.5,3));
    }
    const step = Math.max(1,Math.ceil(maxPower/4));
    for (let p = 0; p <= maxPower; p += step) {
      const y = 4.6*p/maxPower;
      path([project(-5,y,-3),project(5,y,-3)],'#42648c65');
      ctx.fillText(p ? '10^'+p : '1',...project(-5.65,y,-3));
    }
    if (!curves.length) {
      ctx.fillText('Choose an algorithm to start',width/2,height/2);
      return;
    }
    path([project(x(n),0,-3),project(x(n),0,3)],'#c4ecff',1.5);
    const lanes = curves.map((curve,i) => ({curve,z:curves.length === 1 ? 0 : (i/(curves.length-1)-.5)*5.5}));
    if (cos < 0) lanes.reverse();
    const labels = [];
    for (const {curve,z} of lanes) {
      const points = [];
      for (let i = 1; i <= n; i++) {
        const y = 4.6*Math.log10(Math.max(1,curve.f(i)))/maxPower;
        points.push(project(x(i),y,z));
      }
      const end = points.at(-1);
      const foot = project(x(n),0,z);
      path(points,curve.light,2.4);
      ctx.lineTo(...foot);
      ctx.lineTo(...project(-5,0,z));
      ctx.fillStyle = curve.light+'26';
      ctx.fill();
      path([end,foot],curve.light+'88');
      ctx.beginPath();
      ctx.arc(...end,4,0,2*Math.PI);
      ctx.fillStyle = curve.light;
      ctx.fill();
      const half = ctx.measureText(curve.label).width/2 + 4;
      const center = end[0];
      let baseline = end[1]-10;
      while (labels.some(label => Math.abs(center-label.center) < half+label.half &&
        Math.abs(baseline-label.baseline) < 14)) baseline -= 15;
      if (baseline < 12) continue;
      labels.push({center,baseline,half});
      if (baseline < end[1]-10) path([[center,baseline+3],[center,end[1]-5]],curve.light+'aa');
      ctx.strokeStyle = '#07172b';
      ctx.lineWidth = 3;
      ctx.strokeText(curve.label,center,baseline);
      ctx.fillText(curve.label,center,baseline);
    }
  }

  function adjust(yaw, pitch, factor = 1) {
    target.yaw += yaw;
    target.pitch = Math.min(1.28,Math.max(.08,target.pitch+pitch));
    target.zoom = Math.min(3,Math.max(.55,target.zoom*factor));
    schedule();
  }
  canvas.onpointerdown = event => {
    if (event.button !== 0 || drag) return;
    canvas.setPointerCapture(event.pointerId);
    drag = event;
  };
  canvas.onpointermove = event => {
    if (drag?.pointerId !== event.pointerId) return;
    adjust((event.clientX-drag.clientX)*.009,(event.clientY-drag.clientY)*.007);
    drag = event;
  };
  canvas.onlostpointercapture = () => { drag = null; };
  canvas.addEventListener('wheel', event => {
    if (event.ctrlKey || !event.deltaY) return;
    event.preventDefault();
    adjust(0,0,Math.exp(-Math.sign(event.deltaY)*.11));
  }, {passive:false});
  function reset() {
    Object.assign(target,home);
    schedule();
  }
  const keys = {ArrowLeft:()=>adjust(-.16,0), ArrowRight:()=>adjust(.16,0),
    ArrowUp:()=>adjust(0,.12), ArrowDown:()=>adjust(0,-.12),
    '+':()=>adjust(0,0,1.2), '-':()=>adjust(0,0,1/1.2), Home:reset};
  canvas.onkeydown = event => {
    if (!Object.hasOwn(keys,event.key)) return;
    event.preventDefault();
    keys[event.key]();
  };
  $('zoom-in').onclick = keys['+'];
  $('zoom-out').onclick = keys['-'];
  $('reset-view').onclick = reset;
  $('switch-view').onclick = () => {
    canvas.hidden = !canvas.hidden;
    $('growth-canvas').hidden = !canvas.hidden;
    $('orbit-tools').hidden = canvas.hidden;
    $('switch-view').textContent = canvas.hidden ? 'Show 3D' : 'Show 2D';
    renderGrowth();
  };
  new ResizeObserver(() => { layout = null; schedule(); }).observe(canvas);
  document.addEventListener('visibilitychange',schedule);
  return schedule;
}
const drawUniverse = createUniverse();

const growthNumber = new Intl.NumberFormat('en', {maximumFractionDigits: 2});
function renderGrowth() {
  const n = Number($('growth-size').value);
  const curves = CURVES.filter((_, index) => selectedCurves.has(index));
  const flat = $('universe').hidden;
  const key = [flat, ...selectedCurves].join(',');
  const container = $('growth-table');
  $('growth-value').textContent = String(n);
  if (container.dataset.selection !== key) {
    container.dataset.selection = key;
    $('growth-scale').textContent = flat ? 'Log scale · input axis fits n' : 'Log scale · one depth lane per algorithm';
    $('growth-checks').querySelectorAll('i').forEach((dot,i) => {
      dot.style.background = flat ? CURVES[i].color : CURVES[i].light;
    });
    $('growth-legend').replaceChildren(...curves.map(curve => {
      const label = el('span');
      const dot = el('i');
      dot.style.background = flat ? curve.color : curve.light;
      label.append(dot, curve.label);
      return label;
    }));
    container.replaceChildren(curves.length ? table(['Algorithm', 'Function', 'Operation count'],
      curves.map(curve => [curve.name, curve.label, ''])) :
      el('p', 'loading-note', 'Select a growth function to display operation counts.'));
  }
  if (curves.length) {
    container.querySelector('th:last-child').textContent = 'Operation count at n = ' + n;
    container.querySelectorAll('tbody tr').forEach((row, i) => {
      const value = curves[i].f(n);
      row.lastElementChild.textContent = value >= 1e9 ? value.toExponential(3) : growthNumber.format(value);
    });
  }
  if (!$('universe').hidden) return drawUniverse();
  const layout = canvasContext($('growth-canvas'));
  if (!layout) return;
  const { ctx, width, height } = layout;
  ctx.clearRect(0, 0, width, height);
  const left = 48, right = width - 16, top = 10, bottom = height - 29;
  const power = Math.max(1, ...curves.map(curve => Math.ceil(Math.log10(curve.f(n)))));
  const x = value => left + (right - left) * (value - 1) / (n - 1);
  const y = value => bottom - (bottom - top) * Math.log10(value) / power;
  ctx.font = '10px Segoe UI, sans-serif';
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'right';
  const step = Math.max(1, Math.ceil(power / 6));
  for (let p = 0; p <= power; p += step) {
    const heightAt = y(10 ** p);
    ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--rule'); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(left, heightAt); ctx.lineTo(right, heightAt); ctx.stroke();
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--muted'); ctx.fillText(p <= 3 ? count(10 ** p) : '10^' + p, left - 7, heightAt);
  }
  ctx.textAlign = 'center';
  for (const tick of [...new Set([1, Math.round(n / 4), Math.round(n / 2), Math.round(n * .75), n])]) {
    ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--rule'); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x(tick), top); ctx.lineTo(x(tick), bottom); ctx.stroke();
    ctx.fillStyle = getComputedStyle(document.documentElement).getPropertyValue('--muted'); ctx.fillText(String(tick), x(tick), bottom + 13);
  }
  for (const curve of curves) {
    ctx.strokeStyle = curve.color;
    ctx.lineWidth = 2.35;
    ctx.beginPath();
    for (let i = 1; i <= n; i++) {
      const value = Math.max(1, curve.f(i));
      if (i === 1) ctx.moveTo(x(i), y(value)); else ctx.lineTo(x(i), y(value));
    }
    ctx.stroke();
    ctx.fillStyle = curve.color; ctx.beginPath(); ctx.arc(x(n), y(curve.f(n)), 3.6, 0, 2 * Math.PI); ctx.fill();
  }
}

function setupGrowth() {
  CURVES.forEach((curve, index) => {
    const checkbox = el('input');
    checkbox.type = 'checkbox';
    checkbox.checked = selectedCurves.has(index);
    const dot = el('i');
    dot.style.background = $('universe').hidden ? curve.color : curve.light;
    const label = el('label', 'curve-check');
    label.append(checkbox, dot, curve.name);
    $('growth-checks').append(label);
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selectedCurves.add(index); else selectedCurves.delete(index);
      renderGrowth();
      animateLab('growth', [label, $('growth-legend')], () => ({opacity:[.7, 1]}), .16);
    });
  });
  $('growth-size').addEventListener('change', () => {
    animateLab('growth', [$('growth-value')], () => ({scale:[.96,1], opacity:[.75,1]}), .16);
  });
  let pending = false;
  $('growth-size').addEventListener('input', () => {
    if (pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      renderGrowth();
    });
  });
}

function heading(title, subtitle, end) {
  const wrap = el('div', 'card-heading');
  const copy = el('div');
  copy.append(el('h3', '', title), el('p', '', subtitle));
  wrap.append(copy);
  if (end) wrap.append(end);
  return wrap;
}

function resultJumps(label, headings) {
  const nav = el('nav', 'result-jumps');
  nav.setAttribute('aria-label', label);
  for (const heading of headings) {
    heading.tabIndex = -1;
    heading.classList.add('result-jump-target');
    nav.append(button(heading.textContent, () => {
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:'start'});
    }, 'button button-small'));
  }
  return nav;
}
async function animateLab(page, nodes, frames, duration = .2, stagger = 0) {
  if (state.page !== page || document.hidden || libraryMotionPreference.matches) return;
  const revision = libraryMotionRevision;
  const motion = await loadLibraryMotion();
  if (!motion || revision !== libraryMotionRevision || document.hidden || libraryMotionPreference.matches) return;
  for (const [index, node] of nodes.entries()) {
    if (!node.isConnected) continue;
    const keyframes = frames(node, index);
    if (!keyframes) continue;
    const effect = motion.animate(node, keyframes, {duration, delay:index * stagger, ease:[.2,.7,.3,1]});
    libraryEffects.add(effect);
    const release = () => libraryEffects.delete(effect);
    Promise.resolve(effect).then(release, release);
  }
}
function renderEvaluation(previousColors) {
  const card = state.evaluation;
  if (!card) return;
  const target = $('evaluation');
  target.className = 'eval-grid';
  const stats = el('div', 'stat-grid');
  for (const [name, value] of [['Published Python rows', card.raw_rows], ['Usable rows', card.usable_rows], ['Held-out rows', card.splits.test.rows], ['Held-out problem groups', card.splits.test.groups]]) {
    const box = el('article', 'card stat');
    box.append(el('small', '', name), el('b', '', count(value)));
    stats.append(box);
  }
  const comparison = el('section', 'card');
  comparison.append(heading('Ablation results', 'Macro-F1 · same held-out test split for every branch'));
  const bars = el('div', 'model-bars');
  for (const key of ['ast', 'codebert', 'hybrid']) {
    const bar = scoreBar(MODES[key], card.models[key].macro_f1, key === 'hybrid', COLORS[key]);
    bar.classList.add('model-bar');
    bars.append(bar);
  }
  const strongest = Math.max(card.models.ast.macro_f1, card.models.codebert.macro_f1);
  const difference = (card.models.hybrid.macro_f1 - strongest) * 100;
  const comparisonNote = difference === 0 ? 'Hybrid matched the best single branch at the reported precision.' :
    'Hybrid scored ' + Math.abs(difference).toFixed(2) + ' percentage points ' + (difference > 0 ? 'above' : 'below') + ' the best single branch.';
  comparison.append(bars, el('p', 'model-takeaway', comparisonNote));
  const overall = el('section', 'card metric-table');
  overall.append(heading('Test metrics', 'Balanced accuracy averages recall across all classes. ECE uses ten equal-width score bins.'),
    table(['Model', 'Accuracy', 'Macro-F1', 'Weighted F1', 'Balanced acc.', 'ECE'], ['ast', 'codebert', 'hybrid'].map(key => {
      const m = card.models[key];
      return [MODES[key], percent(m.accuracy), percent(m.macro_f1), percent(m.weighted_f1), percent(m.balanced_accuracy), percent(m.ece)];
    })));
  const selected = card.models[state.evalMode];
  const matrix = el('section', 'card');
  const picker = el('select');
  picker.setAttribute('aria-label', 'Evaluation model');
  for (const [key, name] of Object.entries(MODES)) {
    const option = el('option', '', name);
    option.value = key;
    picker.append(option);
  }
  picker.value = state.evalMode;
  picker.addEventListener('change', () => {
    const colors = [...matrixWrap.querySelectorAll('td')].map(cell => getComputedStyle(cell).backgroundColor);
    state.evalMode = picker.value;
    renderEvaluation(colors);
    $('evaluation').querySelector('select').focus();
  });
  const pickerLabel = el('label', 'select-wrap');
  pickerLabel.append(picker);
  matrix.append(heading('Confusion matrix', 'Rows show the true class. Columns show the predicted class.', pickerLabel));
  const matrixWrap = table(['Actual ↓ / Predicted →', ...card.labels], selected.confusion.map((row, i) => [card.labels[i], ...row.map(String)]), 'confusion-wrap');
  matrixWrap.querySelector('table').classList.add('confusion-table');
  selected.confusion.forEach((row, i) => {
    const cells = matrixWrap.querySelector('tbody').rows[i].querySelectorAll('td');
    row.forEach((value, j) => {
      cells[j].style.background = 'rgba(134, 96, 231, ' + (.035 + .55 * value / Math.max(1, ...row)) + ')';
      cells[j].classList.toggle('diag', i === j);
    });
  });
  matrix.append(matrixWrap);
  const errors = el('div', 'eval-errors');
  for (const error of selected.common_errors.slice(0, 3)) errors.append(el('p', '', error.actual + ' → ' + error.predicted + ' · ' + error.count + ' examples'));
  errors.append(el('p', '', 'Mean class distance among ordered-class predictions and targets: ' +
    (selected.mean_rank_error === null ? 'Unavailable' : selected.mean_rank_error.toFixed(2) + ' ranks across ' + selected.rank_error_support + ' rows.')));
  matrix.append(errors);
  const classes = el('section', 'card metric-table');
  classes.append(heading('Per-class performance', MODES[state.evalMode] + ' · selected with validation macro-F1'),
    table(['Class', 'Precision', 'Recall', 'F1', 'Support'], selected.class_metrics.map(item =>
      [item.class, percent(item.precision), percent(item.recall), percent(item.f1), count(item.support)])));
  const data = el('section', 'card metric-table');
  data.append(heading('Dataset split', 'Grouped by contest problem and exact AST duplicates · seed ' + card.seed),
    table(['Split', 'Rows', 'Groups', ...card.labels], Object.entries(card.splits).map(([key, value]) =>
      [key, count(value.rows), count(value.groups), ...value.class_counts.map(count)])));
  const exportButton = button('Download evaluation JSON', () => download('complexitylens-evaluation.json', JSON.stringify(card, null, 2), 'application/json'));
  const provenance = el('div', 'eval-errors');
  const names = { over_512_tokens: 'over 512 tokens', parse_failure: 'parse failures', duplicate: 'duplicate ASTs',
    conflicting_duplicate: 'conflicting duplicate labels', unknown_label: 'unknown labels' };
  const exclusions = Object.entries(card.exclusions).filter(([, number]) => number).map(([key, number]) => count(number) + ' ' + names[key]);
  provenance.append(el('p', '', 'Exclusions: ' + exclusions.join(' · ')), exportButton);
  data.append(provenance);
  const metrics = el('section', 'lab-group');
  metrics.append(el('h2', '', 'Detailed evaluation'), overall, matrix, classes);
  const studies = el('section', 'lab-group');
  studies.append(el('h2', '', 'Additional studies'));
  const methodology = el('section', 'lab-group');
  methodology.append(el('h2', '', 'Dataset and methodology'), stats, data);
  target.replaceChildren(comparison, metrics, studies, methodology);
  if (card.linearithmic) {
    const study = card.linearithmic;
    const section = el('section', 'card guide-copy');
    section.append(el('h3', '', 'Linear versus linearithmic'),
      table(['Codeforces test metric', 'Previous contest model', 'Adjusted contest model'], [
        ['O(n log n) classified as O(n)', study.test_before.confusion[3][2], study.test_after.confusion[3][2]],
        ['O(n) classified as O(n log n)', study.test_before.confusion[2][3], study.test_after.confusion[2][3]],
        ['Accuracy', percent(study.test_before.accuracy, 2), percent(study.test_after.accuracy, 2)]
      ]));
    if (card.unseen_contests) {
      section.append(el('h4', '', 'External AtCoder problems'),
        el('p', '', 'Original solution snippets for problem IDs outside the Codeforces dataset. Labels use the documented input assumptions.'),
        table(['Problem','Expected','Previous Auto','Adjusted Auto'], card.unseen_contests.map(row =>
          [row.problem, row.expected, row.before, row.after])));
    }
    studies.append(section);
  }
  if (card.classroom_audit) {
    const audit = card.classroom_audit;
    const section = el('section', 'card guide-copy');
    section.append(el('h3', '', 'Classroom error audit'), el('p', '', 'Auto uses a classroom classifier for familiar single functions and a contest model elsewhere. Compare the original prediction, the routed prediction, and the expected growth.'));
    for (const [key, title] of [['demos', 'Example library'], ['probes', 'Development cases'], ['final_checks', 'Earlier check set'], ['followup', 'Fresh comprehension and loop cases']]) {
      const rows = audit[key];
      if (!rows) continue;
      const correct = field => rows.filter(row => row[field] === row.expected).length;
      const details = el('details', 'static-detail');
      details.append(el('summary', '', title + ' · hybrid ' + correct('before') + '/' + rows.length + ' → Auto ' + correct('after') + '/' + rows.length),
        table(['Snippet', 'Expected', 'Hybrid', 'Auto', 'Route'], rows.map(row => [row.name, row.expected, row.before, row.after, row.routed ? 'Classroom' : audit.contest.route || 'Hybrid'])));
      section.append(details);
    }
    section.append(el('p', '', 'On the contest test split, Auto used the classroom model on ' + audit.contest.routed + ' of ' + audit.contest.total + ' rows. Overall Auto accuracy was ' + percent(audit.contest.after.accuracy, 2) + '.'));
    studies.append(section);
    if (audit.contest.common_errors) {
      const contest = audit.contest;
      const errors = el('section', 'card guide-copy');
      errors.append(el('h3', '', 'Most frequent contest errors'),
        el('p', '', 'Accuracy on ' + contest.total + ' reused test submissions · ' + percent(contest.before.accuracy, 2) + ' hybrid → ' + percent(contest.after.accuracy, 2) + ' Auto.'),
        table(['Actual class','Predicted class','Hybrid errors','Auto errors'], contest.common_errors.map(e =>
          [e.actual,e.predicted,e.before,e.after])));
      studies.append(errors);
    }
  }
  if (card.token_ast) {
    const t = card.token_ast;
    const section = el('section', 'card guide-copy');
    section.append(el('h3', '', 'Token + AST experiment'), el('p', '', 'A ridge classifier combines ' + count(t.vocabulary) +
      ' token sequences with 45 structural features. Validation selected regularization ' + t.penalty + '.'),
      table(['Split', 'Macro-F1'], [['Validation', percent(t.validation_f1, 2)], ['Test', percent(t.test.macro_f1, 2)]]),
      el('p', '', 'Test accuracy ' + percent(t.test.accuracy, 2) + '. The split has been used in earlier experiments.'));
    studies.append(section);
  }
  if (card.ensemble) {
    const ensemble = card.ensemble;
    const block = el('section', 'card guide-copy');
    block.append(el('h3', '', 'Accuracy and review workload'),
      el('p', '', 'Equal-weight ensemble · validation macro-F1 ' + percent(ensemble.validation.macro_f1, 2) +
        ' · test macro-F1 ' + percent(ensemble.test.macro_f1, 2) + '. Choose how many validation cases to accept, then inspect the observed test workload.'));
    const select = el('select', 'button');
    select.setAttribute('aria-label', 'Validation acceptance target');
    for (const point of ensemble.operating_points) {
      const option = el('option', '', percent(point.target, 0) + ' validation acceptance');
      option.value = point.target;
      select.append(option);
    }
    select.value = ensemble.default_target;
    const outcome = el('div');
    const draw = () => {
      const point = ensemble.operating_points.find(p => p.target === Number(select.value));
      const summary = el('p', '', 'Minimum ensemble score ' + percent(point.threshold, 2) + '. The analyzer uses the 50% validation setting.');
      outcome.replaceChildren(summary, table(['Split', 'Accepted', 'Review', 'Coverage', 'Accuracy on accepted'], ['validation','test'].map(key => {
        const s = point[key];
        return [key, count(s.accepted), count(s.total-s.accepted), percent(s.accepted/s.total), s.accepted ? percent(s.correct/s.accepted) : '—'];
      })),table(['True class','Test cases accepted','Test cases available'],card.labels.map((label,i) =>
        [label, count(point.test.accepted_by_class[i]), count(card.splits.test.class_counts[i])])));
    };
    select.addEventListener('change', draw);
    draw();
    block.append(select, outcome);
    studies.append(block);
  }
  if (studies.childElementCount === 1) studies.remove();
  const jumpGroups = [metrics, studies, methodology].filter(group => group.isConnected);
  comparison.after(resultJumps('Model Lab sections', jumpGroups.map(group => group.firstElementChild)));
  if (previousColors) {
    animateLab('models', [...matrixWrap.querySelectorAll('td')], (cell, index) => {
      const color = cell.style.backgroundColor;
      return previousColors[index] === color ? null : {backgroundColor:[previousColors[index], color]};
    });
  } else {
    animateLab('models', [...bars.querySelectorAll('.prob-track i')], () => ({scaleX:[0,1]}), .28);
  }
}

async function loadEvaluation() {
  try {
    const response = await fetch('/api/evaluation');
    if (!response.ok) throw new Error('Evaluation unavailable');
    state.evaluation = await response.json();
    renderEvaluation();
  } catch (error) {
    $('evaluation').replaceChildren(el('div', 'card loading-note', 'The saved evaluation is unavailable. Check the local model folder and setup guide.'));
  }
}

const guideMotion = new IntersectionObserver(entries => {
  const stage = entries[0];
  if (!stage?.isIntersecting || state.page !== 'guide' || document.hidden) return;
  guideMotion.unobserve(stage.target);
  animateLab('guide', [...stage.target.querySelectorAll('.pipeline > *')],
    () => ({opacity:[.65,1], translate:['0 5px','0 0']}), .24, .025);
}, {threshold:.25});
function route() {
  const hash = location.hash.slice(1);
  const sample = hash.startsWith('example-') ? EXAMPLES.find(item => item.id === hash.slice(8)) : null;
  state.page = Object.hasOwn(ROUTES, hash) ? hash : 'analyzer';
  presentation.hidden = state.page !== 'analyzer';
  if (state.page !== 'analyzer') setPresentation(false);
  for (const page of Object.keys(ROUTES)) $('page-' + page).hidden = page !== state.page;
  for (const item of document.querySelectorAll('[data-route]')) {
    if (item.dataset.route === state.page) item.setAttribute('aria-current', 'page'); else item.removeAttribute('aria-current');
  }
  $('crumb').textContent = ROUTES[state.page];
  if (sample) {
    history.replaceState(null, '', '#analyzer');
    loadExample(sample);
  }
  if (state.page === 'examples') renderExamples();
  syncLibraryMotion();
  guideMotion.disconnect();
  if (state.page === 'guide') guideMotion.observe(document.querySelector('.guide-pipeline'));
  if (state.page === 'growth') requestAnimationFrame(renderGrowth);
  if (state.page === 'models') {
    if (state.evaluation) renderEvaluation(); else loadEvaluation();
  }
  window.scrollTo(0, 0);
}

const navigationIcons = ['\uE943', '\uE8FD', '\uE8F1', '\uE9D2', '\uE950', '\uE8AB', '\uE82D'];
document.querySelectorAll('[data-route]').forEach((item, index) => {
  item.title = ROUTES[item.dataset.route];
  item.setAttribute('aria-label', item.title);
  item.querySelector('.nav-icon').textContent = navigationIcons[index];
});
$('collapse').onclick = () => {
  const compact = document.body.classList.toggle('compact');
  $('collapse').setAttribute('aria-expanded', String(!compact));
  refreshCharts();
  saveLayout();
};
function refreshCharts() {
  if (state.page === 'growth') requestAnimationFrame(renderGrowth);
}
$('theme').onclick = () => {
  const light = document.documentElement.dataset.theme === 'night';
  document.documentElement.dataset.theme = light ? 'light' : 'night';
  $('theme').textContent = light ? '\uE708' : '\uE706';
  $('theme').title = light ? 'Switch to dark mode' : 'Switch to light mode';
  $('theme').setAttribute('aria-label', $('theme').title);
  refreshCharts();
};

for (const example of EXAMPLES) {
  const option = el('option', '', example.name);
  option.value = example.id;
  $('sample-select').append(option);
}
$('sample-select').addEventListener('change', event => {
  const example = EXAMPLES.find(item => item.id === event.target.value);
  if (example) loadExample(example);
});
$('upload').addEventListener('click', () => $('file').click());
async function openPythonFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith('.py')) { showError('Choose a .py file.'); return; }
  if (file.size > 32768) { showError('This file exceeds the 32 KiB source limit.'); return; }
  try {
    const code = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()).replace(/\r\n?/g, '\n');
    replaceSource(code, file.name);
    location.hash = 'analyzer';
    source.focus();
  } catch (error) { showError('The file could not be read as UTF-8 Python source.'); }
}
$('file').addEventListener('change', event => {
  openPythonFile(event.target.files[0]);
  event.target.value = '';
});
const editor = document.querySelector('.editor');
editor.addEventListener('dragover', event => {
  if (!event.dataTransfer.types.includes('Files')) return;
  event.preventDefault();
  editor.classList.add('drop-target');
});
editor.addEventListener('dragleave', event => {
  if (!editor.contains(event.relatedTarget)) editor.classList.remove('drop-target');
});
editor.addEventListener('drop', event => {
  if (!event.dataTransfer.files.length) return;
  event.preventDefault();
  editor.classList.remove('drop-target');
  openPythonFile(event.dataTransfer.files[0]);
});
$('save-source').addEventListener('click', () => {
  const name = state.name.toLowerCase().endsWith('.py') ? state.name : 'analysis.py';
  download(name, source.value, 'text/x-python;charset=utf-8');
});
$('clear-source').addEventListener('click', () => { replaceSource('', 'scratch.py'); source.focus(); });
source.addEventListener('scroll', syncScroll);
source.addEventListener('input', () => {
  state.line = 0;
  if (state.preview) {
    state.preview = null;
    renderReport();
  }
  if (state.sample && source.value !== state.sample.code) {
    state.sample = null;
    $('sample-select').value = '';
  }
  if (state.report && state.report.code !== source.value) {
    state.report = null;
    renderReport();
  }
  showError('');
  renderEditor();
  scheduleDraft();
});
source.addEventListener('keydown', event => {
  if (event.key === 'Tab' && !event.shiftKey) {
    event.preventDefault();
    source.setRangeText('    ', source.selectionStart, source.selectionEnd, 'end');
    source.dispatchEvent(new Event('input'));
  }
});
document.addEventListener('keydown', event => {
  if (!(event.ctrlKey || event.metaKey)) return;
  if (event.key.toLowerCase() === 'k') {
    event.preventDefault();
    if ($('command-menu').open) $('command-menu').close();
    else $('open-commands').click();
  } else if (event.key.toLowerCase() === 'o') {
    event.preventDefault();
    $('file').click();
  } else if (event.key.toLowerCase() === 's' && state.page === 'analyzer') {
    event.preventDefault();
    $('save-source').click();
  } else if (event.key === 'Enter' && state.page === 'analyzer' && !$('command-menu').open) {
    event.preventDefault();
    analyze();
  }
});
$('analyze').addEventListener('click', analyze);
$('quick-check').addEventListener('click', () => analyze('preview'));
for (const id of ['fixed-lengths', 'callback-costs']) $(id).addEventListener('input', () => {
  state.assumptionsRevision = (state.assumptionsRevision || 0) + 1;
  state.report = state.preview = null;
  showError('');
  renderReport();
});
const commandMenu = $('command-menu');
const commandSearch = $('command-search');
$('presentation').onclick = () => setPresentation(!document.body.classList.contains('presentation'));
async function checkForUpdates() {
  if (!state.desktop || !state.key) {
    toast('Update checks are available in the Windows app.');
    return;
  }
  const dialog = $('update-dialog');
  const status = $('update-status');
  const install = $('update-install');
  const close = $('update-close');
  const progress = $('update-progress');
  progress.hidden = true;
  const busy = value => {
    close.disabled = value;
    install.disabled = value;
  };
  dialog.oncancel = event => { if (close.disabled) event.preventDefault(); };
  status.textContent = 'Checking GitHub for updates…';
  install.hidden = true;
  busy(true);
  dialog.showModal();
  try {
    const release = await desktopWorkspace({action:'check_update'});
    if (!release.available) {
      status.textContent = 'You’re up to date. Installed version ' + release.current + '.';
      return;
    }
    status.textContent = 'Version ' + release.available + ' is available (' +
      Math.ceil(release.size / 1024 ** 2) + ' MiB). ComplexityLens will restart after installing.';
    install.hidden = false;
    install.onclick = async () => {
      busy(true);
      status.textContent = 'Preparing download…';
      progress.value = 0;
      progress.hidden = false;
      let polling = true;
      const reportProgress = async () => {
        while (polling) {
          try {
            const update = await desktopWorkspace({action:'update_progress'});
            if (polling && update.phase === 'downloading' && update.total) {
              const percent = Math.floor(update.received / update.total * 100);
              progress.value = percent;
              status.textContent = percent === 100 ? 'Verifying the installer…' :
                'Downloading ' + release.available + ' · ' + percent + '%';
            }
          } catch { /* The install request reports failures. */ }
          await new Promise(resolve => setTimeout(resolve, 250));
        }
      };
      reportProgress();
      try {
        clearTimeout(draftTimer);
        await draftWrite;
        await layoutWrite.catch(() => {});
        await desktopWorkspace({action:'write_layout', ...currentLayout()});
        await desktopWorkspace({source:source.value, name:state.name || 'scratch.py'});
        await desktopWorkspace({action:'install_update', version:release.available});
        polling = false;
        progress.value = 100;
        status.textContent = 'Installing the update. ComplexityLens will restart.';
        install.hidden = true;
      } catch (error) {
        polling = false;
        progress.hidden = true;
        status.textContent = error.message;
        busy(false);
      }
    };
  } catch (error) {
    status.textContent = error.message;
  } finally {
    busy(false);
  }
}
const commands = [
  ['Check for updates', '', checkForUpdates],
  ['Reset layout', '', () => { setPresentation(false); applyLayout(null); saveLayout(); }],
  ['Open binary search walkthrough', '', () => $('binary-walkthrough').click()],
  ['Analyze current code', 'Ctrl Enter', () => { location.hash = 'analyzer'; analyze(); }],
  ['Open Python file', 'Ctrl O', () => $('file').click()],
  ['Save Python file', 'Ctrl S', () => $('save-source').click()],
  ['New Python draft', '', () => { location.hash = 'analyzer'; $('clear-source').click(); }],
  ...Object.entries(ROUTES).map(([id, label]) => ['Go to ' + label, '', () => { location.hash = id; }])
];
$('binary-walkthrough').addEventListener('click', () => {
  replaceSource(BINARY_SEARCH_EXAMPLE, 'binary_search.py');
  state.mode = 'auto';
  location.hash = 'analyzer';
  analyze('preview');
});
function renderCommands() {
  const query = commandSearch.value.trim().toLowerCase();
  const results = commands.filter(([label]) => label.toLowerCase().includes(query));
  $('command-items').replaceChildren(...results.map(([label, shortcut, action]) => {
    const item = button(label, () => { commandMenu.close(); action(); }, '');
    if (shortcut) item.append(el('kbd', '', shortcut));
    return item;
  }));
  if (!results.length) $('command-items').append(el('p', '', 'No matching commands.'));
}
$('open-commands').addEventListener('click', () => {
  commandSearch.value = '';
  renderCommands();
  commandMenu.showModal();
  commandSearch.focus();
});
$('close-commands').addEventListener('click', () => commandMenu.close());
commandSearch.addEventListener('input', renderCommands);
$('command-items').addEventListener('keydown', event => {
  if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
  event.preventDefault();
  const next = event.key === 'ArrowDown' ? event.target.nextElementSibling : event.target.previousElementSibling;
  (next || commandSearch).focus();
});
commandSearch.addEventListener('keydown', event => {
  const first = $('command-items').querySelector('button');
  if (!first) return;
  if (event.key === 'ArrowDown') { event.preventDefault(); first.focus(); }
  if (event.key === 'Enter') { event.preventDefault(); first.click(); }
});
$('detail-tabs').addEventListener('click', event => {
  if (!event.target.dataset.tab) return;
  state.tab = event.target.dataset.tab;
  renderDetails();
  saveLayout();
});
$('detail-tabs').addEventListener('keydown', event => {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  const tabs = [...$('detail-tabs').querySelectorAll('button')];
  if (!tabs.includes(event.target)) return;
  const current = tabs.indexOf(event.target);
  const next = { ArrowLeft: (current + tabs.length - 1) % tabs.length, ArrowRight: (current + 1) % tabs.length, Home: 0, End: tabs.length - 1 }[event.key];
  event.preventDefault();
  tabs[next].click();
  tabs[next].focus();
});
$('clear-history').addEventListener('click', () => { state.history = []; renderHistory(); });
$('copy-report').addEventListener('click', async () => {
  if (!state.report) return;
  try {
    await navigator.clipboard.writeText(markdown(state.report));
    toast('Markdown report copied');
  } catch (error) { toast('Clipboard unavailable. Use Download report.'); }
});
$('export-report').addEventListener('change', event => {
  const kind = event.target.value;
  event.target.value = '';
  if (!state.report || !kind) return;
  if (kind === 'md') download('complexitylens-report.md', markdown(state.report), 'text/markdown;charset=utf-8');
  else {
    const { name, result, date, sample } = state.report;
    const workedExample = sample ? { cost: sample.cost, explanation: sample.note } : null;
    download('complexitylens-report.json', JSON.stringify({ name, date, workedExample, ...result }, null, 2), 'application/json');
  }
  toast('Report downloaded');
});
window.addEventListener('hashchange', route);
window.addEventListener('resize', () => {
  if (state.page === 'growth' && !$('growth-canvas').hidden) requestAnimationFrame(renderGrowth);
});
const nestedLoop = 'def checksum(values: list):\n    total = 0\n    for x in values:\n        for j in range(8):\n            total += x + j\n    return total';
const scanLoop = 'def squares(values: list):\n    total = 0\n    for x in values:\n        total += x * x\n    return total';
const pairs = [
  { name: 'Change one loop bound', a: nestedLoop, b: nestedLoop.replace('range(8)', 'range(len(values))'),
    question: 'Both versions contain two nested loops. What happens when the inner bound depends on the input length?',
    answer: 'Faster growth', reason: 'For n elements the inner statement runs 8n times in the original and n² times in the variant.' },
  { name: 'Rename a variable', a: scanLoop, b: scanLoop.replaceAll('total', 'accumulator'),
    question: 'Can a local variable name influence a model score even when the algorithm is identical?',
    answer: 'Same growth', reason: 'Both functions visit each element once. Consistently renaming the accumulator preserves the work.' },
  { name: 'Remove redundant passes', a: 'def repeat_sum(values: list):\n    total = 0\n    for x in values:\n        for y in values:\n            total += y\n    return total',
    b: 'def repeat_sum(values: list):\n    return len(values) * sum(values)',
    question: 'For a list of integers, can the same total be computed with fewer passes?',
    answer: 'Slower growth', reason: 'The original adds every element n times. The variant sums the list once and multiplies by n, reducing quadratic work to linear work under unit-cost arithmetic.' }
];
let pairRevision = 0;
let editorBaseline = null;

function changedLine(kind, symbol, text) {
  const line = el('span', 'diff-' + kind);
  const marker = el('span', 'diff-marker', symbol);
  marker.setAttribute('aria-hidden', 'true');
  line.append(marker, el('span', 'sr-only', kind === 'added' ? 'Added: ' : 'Removed: '), ' ' + text + '\n');
  return line;
}

function codeDiff(original, variant) {
  const a = original.split('\n'), b = variant.split('\n');
  if (a.length * b.length > 250000) return el('p', '', 'Line highlighting is available for smaller pairs. Both full versions appear in the editors above.');
  const matches = Array.from({length: a.length + 1}, () => new Uint32Array(b.length + 1));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      matches[i][j] = a[i] === b[j] ? 1 + matches[i + 1][j + 1] : Math.max(matches[i + 1][j], matches[i][j + 1]);
    }
  }
  const diff = el('pre', 'code-diff');
  let i = 0, j = 0;
  while (i < a.length || j < b.length) {
    if (i < a.length && j < b.length && a[i] === b[j]) {
      diff.append(el('span', '', '  ' + a[i] + '\n'));
      i++;
      j++;
    } else if (i < a.length && (j === b.length || matches[i + 1][j] >= matches[i][j + 1])) {
      diff.append(changedLine('removed', '−', a[i++]));
    } else {
      diff.append(changedLine('added', '+', b[j++]));
    }
  }
  return diff;
}
function resetPairResult() {
  pairRevision++;
  $('pair-results').hidden = true;
  $('pair-run').disabled = false;
}
function loadPair() {
  const pair = pairs[Number($('pair-select').value)];
  if (!pair) {
    $('pair-question').textContent = 'Compare your original and revised code. Both versions are editable.';
    resetPairResult();
    return;
  }
  $('pair-a').value = pair.a;
  $('pair-b').value = pair.b;
  $('pair-question').textContent = pair.question;
  $('pair-guess').value = 'Same growth';
  resetPairResult();
}
async function analyzeVersion(code, label) {
  const response = await fetch('/api/analyze', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Workbench-Key': state.key }, body: JSON.stringify({source: code}) });
  const result = await response.json();
  if (!response.ok) throw new Error(label + (result.line ? ', line ' + result.line : '') + ' — ' + result.error);
  return result;
}
async function comparePair() {
  const revision = ++pairRevision;
  const pair = pairs[Number($('pair-select').value)];
  const codes = [$('pair-a').value, $('pair-b').value];
  const guess = $('pair-guess').value;
  const panel = $('pair-results');
  panel.hidden = false;
  panel.replaceChildren(el('p', '', 'Analyzing both versions locally…'));
  $('pair-run').disabled = true;
  try {
    if (!state.key) await connect();
    const [a, b] = await Promise.all(codes.map((code, index) => analyzeVersion(code, index ? 'Variant' : 'Original')));
    if (revision !== pairRevision) return;
    const guided = pair && codes[0] === pair.a && codes[1] === pair.b;
    const outcome = el('h3', '', guided ? (guess === pair.answer ? 'Prediction matched' : 'Prediction differed') : 'Custom comparison');
    const resultHeading = el('header', 'pair-result-heading');
    resultHeading.append(outcome);
    panel.replaceChildren(resultHeading, el('p', '', guided ? pair.answer + '. ' + pair.reason : 'Your prediction was “' + guess + '”. Review the two bounds with their input definitions and assumptions.'));
    const highlights = el('section', 'pair-highlights');
    const describe = result => result.symbolic ? result.symbolic.bound + ' ' + Object.entries(result.symbolic.inputs).map(([key, value]) => key + ' = ' + value).join(', ') : 'Outside supported patterns';
    highlights.append(table(['Result', 'Original', 'Variant'], [
      ['Static upper bound', describe(a), describe(b)],
      ['Auto classification', autoEstimate(a).label, autoEstimate(b).label]
    ]));
    const conditions = [...new Set([a.symbolic?.conditions, b.symbolic?.conditions].filter(Boolean))];
    for (const condition of conditions) highlights.append(el('p', '', condition));
    panel.append(highlights);
    const details = el('section', 'lab-group pair-details');
    const changesHeading = el('h4', '', 'Code changes');
    const sensitivityHeading = el('h4', '', 'Model sensitivity');
    const structureHeading = el('h4', '', 'Structural changes');
    const diffKey = el('p', 'diff-key');
    diffKey.append(el('span', '', '+ Added'), el('span', '', '− Removed'));
    details.append(el('h3', '', 'Comparison details'), changesHeading, diffKey, codeDiff(...codes));
    resultHeading.append(resultJumps('Experiment result sections', [changesHeading, sensitivityHeading, structureHeading]));
    const rows = Object.entries(MODES).map(([key, name]) => {
      const left = a.models[key], right = b.models[key];
      const shift = left.probabilities.reduce((sum, p, i) => sum + Math.abs(p - right.probabilities[i]), 0) / 2;
      return [name, left.label, right.label, percent(shift, 2)];
    });
    details.append(sensitivityHeading, table(['Branch', 'Original class', 'Variant class', 'Score shift'], rows),
      el('p', '', 'Score shift is total variation distance across the seven class scores. Zero means identical distributions. A branch can change its scores while keeping the same top class.'));
    if (a.token_ast && b.token_ast) details.append(el('p', '', 'Token + AST classification · ' + a.token_ast + ' → ' + b.token_ast));
    const changes = Object.keys(a.features).filter(key => a.features[key] !== b.features[key]);
    details.append(structureHeading);
    details.append(changes.length ? table(['AST feature', 'Original', 'Variant'], changes.map(key => [key, a.features[key], b.features[key]])) : el('p', '', 'All 45 AST features matched.'));
    panel.append(details, button('Download experiment', () => download('complexitylens-experiment.json', JSON.stringify({ original: {source: codes[0], analysis: a}, variant: {source: codes[1], analysis: b}, prediction: guess, reference: guided ? pair.reason : null }, null, 2), 'application/json')));
    animateLab('experiments', [resultHeading, highlights, details],
      () => ({opacity:[.65,1], translate:['0 5px','0 0']}));
  } catch (error) {
    if (revision === pairRevision) panel.replaceChildren(el('p', '', error.message));
  } finally {
    if (revision === pairRevision) $('pair-run').disabled = false;
  }
}
pairs.forEach((pair, index) => {
  const option = el('option', '', pair.name);
  option.value = index;
  $('pair-select').append(option);
});
const customPair = el('option', '', 'Custom code');
customPair.value = 'custom';
$('pair-select').append(customPair);
$('save-baseline').addEventListener('click', () => {
  if (!source.value.trim()) {
    $('baseline-status').textContent = 'Enter code before saving a baseline.';
    return;
  }
  editorBaseline = source.value;
  $('compare-baseline').disabled = false;
  $('baseline-status').textContent = 'Baseline saved for this session. Edit the code to create a variant.';
});
$('compare-baseline').addEventListener('click', () => {
  $('pair-select').value = 'custom';
  $('pair-a').value = editorBaseline;
  $('pair-b').value = source.value;
  $('pair-guess').value = 'Same growth';
  loadPair();
  location.hash = 'experiments';
});
$('pair-select').addEventListener('change', loadPair);
for (const id of ['pair-a', 'pair-b', 'pair-guess']) $(id).addEventListener('input', resetPairResult);
$('pair-run').addEventListener('click', comparePair);
let outlineVersion = 0;
let outlineSelection = null;
let outlineName = 'pasted.py';
function invalidateOutline() {
  outlineVersion++;
  outlineSelection = null;
  $('outline-preview').hidden = true;
  outlineButtons = [];
  $('outline-list').replaceChildren();
  $('outline-filter-label').hidden = true;
  $('outline-filter').value = '';
  $('outline-message').textContent = '';
}
async function readOutline(line) {
  const version = ++outlineVersion;
  $('outline-preview').hidden = true;
  outlineSelection = null;
  if (line === undefined) {
    outlineButtons = [];
    $('outline-list').replaceChildren();
    $('outline-filter').value = '';
    $('outline-filter-label').hidden = true;
  }
  $('outline-message').textContent = 'Reading Python syntax…';
  const code = $('outline-source').value;
  try {
    if (!state.key) await connect();
    const response = await fetch('/api/outline', {method:'POST', headers:{'Content-Type':'application/json','X-Workbench-Key':state.key},
      body: JSON.stringify({source:code, line})});
    const data = await response.json();
    if (version !== outlineVersion) return;
    if (!response.ok) throw new Error((data.line ? 'Line ' + data.line + ' · ' : '') + data.error);
    if (line === undefined) {
      $('outline-message').textContent = data.functions.length ? 'Choose a function or method.' : 'No function definitions found.';
      $('outline-filter-label').hidden = data.functions.length < 2;
      outlineButtons = data.functions.map(entry => button(entry.name + ' · L' + entry.definition, () => readOutline(entry.definition)));
      updateLibraryList($('outline-list'), outlineButtons);
    } else {
      outlineSelection = data;
      $('outline-message').textContent = '';
      $('outline-preview').hidden = false;
      $('outline-title').textContent = data.name;
      $('outline-location').textContent = outlineName + ' · original lines ' + data.start + '–' + data.end +
        (data.reformatted ? ' · reformatted from the syntax tree' : '') + '. Analysis uses this function in isolation.';
      $('outline-code').textContent = data.source;
      if (state.page === 'functions' && !document.hidden && !libraryMotionPreference.matches) {
        const motion = await loadLibraryMotion();
        if (motion && version === outlineVersion && state.page === 'functions' &&
            !document.hidden && !libraryMotionPreference.matches) {
          playLibraryEntrance(motion, [$('outline-preview')]);
        }
      }
    }
  } catch (error) {
    if (version === outlineVersion) $('outline-message').textContent = error.message;
  }
}
function openEditorOutline() {
  invalidateOutline();
  outlineName = state.name;
  $('outline-name').textContent = outlineName;
  $('outline-source').value = source.value;
  location.hash = 'functions';
  readOutline();
}
$('outline-editor').addEventListener('click', openEditorOutline);
$('outline-source').addEventListener('input', invalidateOutline);
$('outline-filter').addEventListener('input', event => {
  const query = event.target.value.trim().toLowerCase();
  const buttons = outlineButtons.filter(item => item.textContent.toLowerCase().includes(query));
  updateLibraryList($('outline-list'), buttons);
  $('outline-message').textContent = buttons.length ? 'Choose a function or method.' : 'No function names match.';
});
$('outline-run').addEventListener('click', () => readOutline());
$('outline-upload').addEventListener('click', () => $('outline-file').click());
$('outline-file').addEventListener('change', async event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (!file) return;
  invalidateOutline();
  const version = outlineVersion;
  try {
    if (!file.name.toLowerCase().endsWith('.py') || file.size > 32768) throw new Error('Choose a UTF-8 .py file up to 32 KiB.');
    const text = new TextDecoder('utf-8', {fatal:true}).decode(await file.arrayBuffer());
    if (version !== outlineVersion) return;
    outlineName = file.name;
    $('outline-name').textContent = outlineName;
    $('outline-source').value = text.replace(/\r\n?/g, '\n');
    readOutline();
  } catch (error) {
    if (version === outlineVersion) $('outline-message').textContent = error.message;
  }
});
$('outline-open').addEventListener('click', () => {
  if (!outlineSelection) return;
  replaceSource(outlineSelection.source, outlineName + ' · ' + outlineSelection.name + ' (L' + outlineSelection.start + ')');
  location.hash = 'analyzer';
  analyze();
});
loadPair();
setupGrowth();
loadExample(EXAMPLES[0], false);
route();
const initialDraftRevision = draftRevision;
const initialLayoutRevision = layoutRevision;
try { applyLayout(JSON.parse(localStorage.getItem('analyzer-layout'))); } catch {}
connect().then(async status => {
  if (status.desktop) {
    try {
      const draft = await desktopWorkspace({ action: 'read' });
      if (typeof draft.source === 'string' && draftRevision === initialDraftRevision) {
        replaceSource(draft.source, draft.name || 'scratch.py');
        $('draft-status').textContent = 'Draft restored';
      }
    } catch {
      $('draft-status').textContent = 'Draft unavailable';
    }
    state.desktop = true;
    desktopWorkspace({action:'read_update_result'}).then(result => {
      if (result.message) toast(result.message);
    }).catch(() => {});
    try {
      const layout = await desktopWorkspace({action:'read_layout'});
      if (layoutRevision === initialLayoutRevision) applyLayout(layout);
      else saveLayout();
    } catch { /* Keep the current layout if its preferences cannot be read. */ }
    if (draftRevision !== initialDraftRevision && $('draft-status').textContent !== 'Draft restored') scheduleDraft();
  }
  if (!status.desktop && status.ready && state.page === 'analyzer' && !state.report && state.sample && !state.busy) analyze();
}).catch(() => {
  $('local-state').classList.add('offline');
  $('local-state').replaceChildren(el('i'), 'Local server unavailable');
});
