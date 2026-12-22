'use strict';

function buildAnalysisScene(lines, highlightLine, jumpToLine) {
  const values = [7, 2, 5, 8, 3];
  const pairs = values.flatMap((left, i) => values.slice(i + 1).map(right => ({
    left, right, total: left + right
  })));
  const kept = pairs.filter(pair => pair.total % 2 === 0);
  const ascending = [...kept].sort((a, b) => a.total - b.total);
  const stages = [
    { name: 'Check pairs', line: lines.pairs, summary: pairs.length + ' unordered pairs' },
    { name: 'Grow the list', line: lines.growth, summary: kept.length + ' of ' + pairs.length + ' sums are even' },
    { name: 'Sort the list', line: lines.sort, summary: ascending.map(pair => pair.total).join(' → ') }
  ];
  const make = (tag, css, text) => {
    const element = document.createElement(tag);
    element.className = css;
    element.textContent = text ?? '';
    return element;
  };
  const section = make('section', 'analysis-scene');
  const heading = make('h4', 'scene-heading', 'Pair analysis in 3D');
  const sample = make('p', 'scene-sample', 'Example input [' + values.join(', ') + '] · your code is not executed');
  const controls = make('div', 'scene-controls');
  const viewport = make('div', 'scene-viewport');
  const board = make('div', 'scene-board');
  const status = make('p', 'scene-status');
  status.setAttribute('aria-live', 'polite');
  viewport.append(board);
  section.append(heading, sample, controls, viewport, status);
  let active = 0;
  const buttons = stages.map(({ name, line }, index) => {
    const button = make('button', 'scene-stage', name);
    button.type = 'button';
    button.addEventListener('click', () => select(index));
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

  const tiles = pairs.map((pair, index) => {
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
    status.textContent = stage.summary;
    sourceButton.textContent = 'Go to line ' + stage.line;
    tiles.forEach((tile, i) => {
      const pair = pairs[i];
      const selected = kept.includes(pair);
      const rank = index === 0 ? i : (index === 1 ? kept : ascending).indexOf(pair);
      tile.dataset.kept = String(selected);
      tile.dataset.visible = String(rank !== -1);
      tile.tabIndex = rank === -1 ? -1 : 0;
      tile.disabled = rank === -1;
      tile.setAttribute('aria-hidden', String(rank === -1));
      tile.setAttribute('aria-label', pair.left + ' plus ' + pair.right + ' equals ' + pair.total);
      const position = rank === -1 ? i : rank;
      tile.style.setProperty('--tile-x', (position % 5) * 20 + '%');
      tile.style.setProperty('--tile-y', Math.floor(position / 5) * 50 + '%');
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
  select(0);
  return section;
}
