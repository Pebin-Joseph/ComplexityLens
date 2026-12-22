'use strict';

function buildAnalysisScene(lines, highlightLine, jumpToLine) {
  const defaultInput = '7, 2, 5, 8, 3';
  const stages = [
    { name: 'Check pairs', line: lines.pairs },
    { name: 'Grow the list', line: lines.growth },
    { name: 'Sort the list', line: lines.sort }
  ];
  const make = (tag, css, text) => {
    const element = document.createElement(tag);
    element.className = css;
    element.textContent = text ?? '';
    return element;
  };
  const section = make('section', 'analysis-scene');
  const heading = make('h4', 'scene-heading', 'Pair analysis in 3D');
  const sample = make('form', 'scene-sample-form');
  const label = make('label', 'scene-sample', 'Sample input');
  const input = make('input', 'scene-sample-input');
  input.value = defaultInput;
  input.maxLength = 40;
  input.spellcheck = false;
  label.append(input);
  const apply = make('button', 'button button-small', 'Apply');
  apply.type = 'submit';
  const feedback = make('p', 'scene-sample', 'Use 2–6 integers from −999 to 999, separated by commas.');
  feedback.setAttribute('aria-live', 'polite');
  sample.append(label, apply, feedback);
  const controls = make('div', 'scene-controls');
  const transport = make('div', 'scene-transport');
  const play = make('button', 'button button-small scene-play', 'Play');
  const step = make('button', 'button button-small scene-step', 'Step');
  play.type = step.type = 'button';
  transport.append(play, step);
  const viewport = make('div', 'scene-viewport');
  const board = make('div', 'scene-board');
  const status = make('p', 'scene-status');
  const tray = make('div', 'scene-tray');
  const count = make('strong', 'scene-count');
  const chips = make('div', 'scene-chips');
  tray.append(count, chips);
  tray.setAttribute('aria-label', 'Result tray');
  count.setAttribute('aria-live', 'polite');
  viewport.append(board);
  section.append(heading, sample, controls, transport, viewport, status, tray);
  let active = 0;
  let cursor = 0;
  let timer = null;
  let pairs = [], kept = [], ascending = [], tiles = [];
  const buttons = stages.map(({ name, line }, index) => {
    const button = make('button', 'scene-stage', name);
    button.type = 'button';
    button.addEventListener('click', () => {
      pause();
      cursor = index === 0 ? 0 : pairs.length;
      select(index);
    });
    button.addEventListener('pointerenter', () => highlightLine(line));
    button.addEventListener('pointerleave', () => highlightLine(0));
    button.addEventListener('focus', () => highlightLine(line));
    button.addEventListener('blur', () => highlightLine(0));
    controls.append(button);
    return button;
  });
  const sourceButton = make('button', 'button button-small scene-source');
  sourceButton.type = 'button';
  sourceButton.addEventListener('click', () => jumpToLine(stages[active].line));
  section.append(sourceButton);

  function createTile(pair, index) {
    const tile = make('button', 'scene-tile');
    tile.type = 'button';
    tile.append(make('small', 'scene-operation', pair.left + ' + ' + pair.right),
      make('strong', 'scene-value', pair.total));
    tile.addEventListener('pointerenter', () => highlightLine(tileLine(pair)));
    tile.addEventListener('pointerleave', () => highlightLine(0));
    tile.addEventListener('focus', () => highlightLine(tileLine(pair)));
    tile.addEventListener('blur', () => highlightLine(0));
    tile.addEventListener('click', () => jumpToLine(tileLine(pair)));
    tile.style.setProperty('--tile-delay', Math.min(index, 8) * 13 + 'ms');
    board.append(tile);
    return tile;
  }

  function reset(values) {
    pause();
    cursor = 0;
    pairs = values.flatMap((left, i) => values.slice(i + 1).map(right => ({ left, right, total: left + right })));
    kept = pairs.filter(pair => pair.total % 2 === 0);
    ascending = [...kept].sort((a, b) => a.total - b.total);
    board.replaceChildren();
    chips.replaceChildren();
    board.style.setProperty('--scene-rows', Math.ceil(pairs.length / 5));
    tiles = pairs.map(createTile);
    select(0);
  }

  function pause() {
    clearInterval(timer);
    timer = null;
    play.textContent = 'Play';
  }

  function advance() {
    if (active === 2) return;
    if (cursor === pairs.length) {
      select(2);
      highlightLine(lines.sort);
      pause();
      return;
    }
    const pair = pairs[cursor++];
    select(1);
    highlightLine(kept.includes(pair) ? lines.growth : lines.filter);
  }

  play.addEventListener('click', () => {
    if (timer !== null) { pause(); return; }
    if (active === 2) { cursor = 0; select(0); }
    play.textContent = 'Pause';
    timer = setInterval(() => {
      if (section.isConnected && section.getClientRects().length) advance();
      else pause();
    }, 620);
  });
  step.addEventListener('click', () => { pause(); advance(); });
  sample.addEventListener('submit', event => {
    event.preventDefault();
    const parts = input.value.split(',').map(part => part.trim());
    if (parts.length < 2 || parts.length > 6 || parts.some(part => !/^[+-]?\d{1,3}$/.test(part))) {
      input.setAttribute('aria-invalid', 'true');
      feedback.textContent = 'Enter 2–6 integers from −999 to 999, separated by commas.';
      return;
    }
    input.removeAttribute('aria-invalid');
    feedback.textContent = 'Sample updated. Your code stays unexecuted.';
    highlightLine(0);
    reset(parts.map(Number));
  });

  function tileLine(pair) {
    if (active === 0) return lines.pairs;
    if (!kept.includes(pair)) return lines.filter;
    return stages[active].line;
  }

  function select(index) {
    active = index;
    section.dataset.stage = String(index);
    const stage = stages[index];
    buttons.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    const collected = active === 2 ? ascending : pairs.slice(0, cursor).filter(pair => kept.includes(pair));
    const last = pairs[cursor - 1];
    status.textContent = index === 0 ? pairs.length + ' unordered pairs' : index === 2
      ? (ascending.map(pair => pair.total).join(' → ') || 'No even sums to sort')
      : cursor + '/' + pairs.length + ' checked · ' + (last ? last.total + (kept.includes(last) ? ' added' : ' skipped') : 'Ready');
    count.textContent = 'Result tray · ' + collected.length + (collected.length === 1 ? ' item' : ' items');
    const previouslyShown = new Map([...chips.children].map(chip => [Number(chip.dataset.index), chip]));
    chips.replaceChildren(...collected.map(pair => {
      const key = pairs.indexOf(pair);
      const chip = previouslyShown.get(key) || make('span', 'scene-chip', pair.total);
      chip.dataset.index = key;
      return chip;
    }));
    step.disabled = index === 2;
    sourceButton.textContent = 'Go to line ' + stage.line;
    tiles.forEach((tile, i) => {
      const pair = pairs[i];
      const selected = kept.includes(pair);
      const rank = index === 2 ? ascending.indexOf(pair) : i;
      tile.dataset.checked = String(i < cursor);
      tile.dataset.current = String(index === 1 && i === cursor - 1);
      tile.dataset.kept = String(selected);
      tile.dataset.visible = String(rank !== -1);
      tile.tabIndex = rank === -1 ? -1 : 0;
      tile.disabled = rank === -1;
      tile.setAttribute('aria-hidden', String(rank === -1));
      tile.setAttribute('aria-label', pair.left + ' plus ' + pair.right + ' equals ' + pair.total);
      const position = rank === -1 ? i : rank;
      tile.style.setProperty('--tile-x', (position % 5) * 20 + '%');
      tile.style.setProperty('--tile-y', Math.floor(position / 5) * 100 / Math.ceil(pairs.length / 5) + '%');
      tile.style.setProperty('--tile-z', (rank === -1 ? -30 : index * 9 + (position % 5) * 3) + 'px');
    });
  }

  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  viewport.addEventListener('pointermove', event => {
    if (reduced.matches || event.pointerType === 'touch') return;
    const rect = viewport.getBoundingClientRect();
    const clamp = value => Math.max(0, Math.min(1, value));
    const x = clamp((event.clientX - rect.left) / rect.width);
    const y = clamp((event.clientY - rect.top) / rect.height);
    board.style.setProperty('--scene-x', (14 - y * 12) + 'deg');
    board.style.setProperty('--scene-y', ((x - .5) * 18) + 'deg');
  });
  viewport.addEventListener('pointerleave', () => {
    board.style.removeProperty('--scene-x');
    board.style.removeProperty('--scene-y');
  });
  reset(defaultInput.split(',').map(Number));
  return section;
}
