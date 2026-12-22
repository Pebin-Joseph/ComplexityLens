'use strict';

const BINARY_SEARCH_EXAMPLE = [
  'def binary_search(values, target):',
  '    lo = 0',
  '    hi = len(values) - 1',
  '    while lo <= hi:',
  '        mid = (lo + hi) // 2',
  '        if values[mid] == target:',
  '            return mid',
  '        elif values[mid] < target:',
  '            lo = mid + 1',
  '        else:',
  '            hi = mid - 1',
  '    return -1'
].join('\n');

function buildBinaryScene(lines, highlightLine, jumpToLine, code) {
  const {host, section, showLine, goToLine} = buildSceneShell('Binary search in 3D', code, highlightLine, jumpToLine);
  const make = sceneElement;
  const values = [2, 5, 8, 11, 14, 17, 20, 23];
  const sample = make('form', 'scene-sample-form');
  const label = make('label', 'scene-sample', 'Target');
  const input = make('input', 'scene-sample-input');
  input.type = 'number';
  input.required = true;
  input.min = '-999';
  input.max = '999';
  input.value = '20';
  label.append(input);
  const apply = make('button', 'button button-small', 'Apply');
  apply.type = 'submit';
  sample.append(label, apply, make('p', 'scene-sample', 'Sorted sample [' + values.join(', ') + ']'));
  const transport = make('div', 'scene-transport');
  const play = make('button', 'button button-small scene-play', 'Play');
  const step = make('button', 'button button-small scene-step', 'Step');
  play.type = step.type = 'button';
  transport.append(play, step);
  const timeline = make('label', 'scene-timeline');
  const position = make('span', 'scene-timeline-label');
  const scrub = make('input', 'scene-scrub');
  scrub.type = 'range';
  scrub.min = '0';
  scrub.step = '1';
  timeline.append(position, scrub);
  const viewport = make('div', 'scene-viewport');
  const board = make('div', 'scene-board binary-board');
  const status = make('p', 'scene-status binary-status');
  status.setAttribute('aria-live', 'polite');
  const range = make('p', 'binary-range');
  const sourceButton = make('button', 'button button-small scene-source');
  sourceButton.type = 'button';
  sourceButton.addEventListener('click', () => goToLine(frames[cursor].line));
  viewport.append(board);
  section.append(sample, transport, timeline, viewport, status, range, sourceButton);
  enableSceneTilt(viewport, board);
  let frames = [], cursor = 0, timer = null;
  const tiles = values.map((value, index) => {
    const tile = make('button', 'scene-tile binary-tile');
    tile.type = 'button';
    tile.append(make('small', 'scene-operation', '[' + index + ']'), make('strong', 'scene-value', value));
    tile.addEventListener('pointerenter', () => showLine(lines.midpoint));
    tile.addEventListener('pointerleave', () => showLine(frames[cursor].line));
    tile.addEventListener('focus', () => showLine(lines.midpoint));
    tile.addEventListener('blur', () => showLine(frames[cursor].line));
    tile.addEventListener('click', () => goToLine(lines.midpoint));
    tile.setAttribute('aria-label', 'Index ' + index + ', value ' + value);
    board.append(tile);
    return tile;
  });

  function pause() {
    clearInterval(timer);
    timer = null;
    play.textContent = 'Play';
  }

  function seek(index) {
    cursor = index;
    const frame = frames[index];
    scrub.value = String(index);
    position.textContent = 'Timeline · ' + index + ' / ' + (frames.length - 1);
    scrub.setAttribute('aria-valuetext', frame.message);
    step.disabled = index === frames.length - 1;
    status.textContent = frame.message;
    range.textContent = frame.lo > frame.hi ? 'Search range is empty'
      : 'Active indices ' + frame.lo + '–' + frame.hi + ' · ' + (frame.hi - frame.lo + 1) + ' candidates';
    sourceButton.textContent = 'Go to line ' + frame.line;
    tiles.forEach((tile, i) => {
      tile.dataset.inRange = String(i >= frame.lo && i <= frame.hi);
      tile.dataset.midpoint = String(i === frame.mid);
      tile.dataset.found = String(frame.found && i === frame.mid || false);
    });
    showLine(frame.line);
  }

  function reset(target) {
    pause();
    let lo = 0, hi = values.length - 1;
    frames = [{lo, hi, line: lines.start, message: 'Start with the full range'}];
    while (lo <= hi) {
      const mid = Math.floor((lo + hi) / 2);
      const value = values[mid];
      frames.push({lo, hi, mid, line: lines.midpoint, message: 'Compare ' + value + ' with ' + target});
      if (value === target) {
        frames.push({lo: mid, hi: mid, mid, found: true, line: lines.found, message: 'Found ' + target + ' at index ' + mid});
        break;
      }
      const goRight = value < target;
      if (goRight) lo = mid + 1;
      else hi = mid - 1;
      frames.push({lo, hi, line: goRight ? lines.right : lines.left,
        message: goRight ? 'Discard the midpoint and everything to its left'
          : 'Discard the midpoint and everything to its right'});
    }
    if (lo > hi) frames.push({lo, hi, line: lines.missing, message: target + ' is not in the list'});
    scrub.max = String(frames.length - 1);
    seek(0);
  }

  function advance() {
    if (cursor < frames.length - 1) seek(cursor + 1);
    if (cursor === frames.length - 1) pause();
  }

  play.addEventListener('click', () => {
    if (timer !== null) { pause(); return; }
    if (cursor === frames.length - 1) seek(0);
    play.textContent = 'Pause';
    timer = setInterval(() => {
      if (section.isConnected && section.getClientRects().length) advance();
      else pause();
    }, 620);
  });
  step.addEventListener('click', () => { pause(); advance(); });
  scrub.addEventListener('input', () => { pause(); seek(Number(scrub.value)); });
  sample.addEventListener('submit', event => {
    event.preventDefault();
    if (input.checkValidity()) reset(input.valueAsNumber);
  });
  reset(Number(input.value));
  return host;
}

function sceneElement(tag, css, text) {
    const element = document.createElement(tag);
    element.className = css;
    element.textContent = text ?? '';
    return element;
}

function buildSceneShell(title, code, highlightLine, jumpToLine) {
  const make = sceneElement;
  const host = make('div', 'scene-host');
  const section = make('section', 'analysis-scene');
  const header = make('div', 'scene-header');
  const heading = make('h4', 'scene-heading', title);
  const expand = make('button', 'button button-small scene-expand', 'Split view');
  expand.type = 'button';
  header.append(heading, expand);
  const dialog = make('dialog', 'scene-dialog');
  dialog.setAttribute('aria-label', title + ' and source code');
  const split = make('div', 'scene-split');
  const sourcePanel = make('section', 'scene-code-panel');
  const sourceHeader = make('div', 'scene-header');
  const close = make('button', 'button button-small scene-close', 'Close split view');
  close.type = 'button';
  sourceHeader.append(make('h4', 'scene-heading', 'Python source'), close);
  const codePane = make('div', 'scene-code');
  codePane.setAttribute('role', 'region');
  codePane.setAttribute('aria-label', 'Source with active line');
  codePane.tabIndex = 0;
  const codeRows = code.split('\n').map((text, index) => {
    const row = make('div', 'scene-code-line');
    const number = make('span', 'scene-code-number', index + 1);
    number.setAttribute('aria-hidden', 'true');
    row.append(number, make('code', '', text || ' '));
    codePane.append(row);
    return row;
  });
  sourcePanel.append(sourceHeader, codePane);
  split.append(sourcePanel);
  dialog.append(split);
  host.append(section, dialog);
  expand.addEventListener('click', () => {
    split.append(section);
    expand.hidden = true;
    dialog.showModal();
    showLine(activeLine);
    close.focus();
  });
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    host.prepend(section);
    expand.hidden = false;
    showLine(activeLine);
    if (host.isConnected) expand.focus();
  });
  let highlightedRow;
  let activeLine;
  function showLine(line) {
    activeLine = line;
    highlightLine(line);
    highlightedRow?.classList.remove('active-scene-code');
    highlightedRow?.removeAttribute('aria-current');
    highlightedRow = codeRows[line - 1];
    if (!highlightedRow) return;
    highlightedRow.classList.add('active-scene-code');
    highlightedRow.setAttribute('aria-current', 'true');
    if (dialog.open) {
      const y = highlightedRow.getBoundingClientRect().top - codePane.getBoundingClientRect().top;
      if (y < 0 || y + highlightedRow.offsetHeight > codePane.clientHeight) {
        codePane.scrollTop += y - codePane.clientHeight / 2;
      }
    }
  }

  function goToLine(line) {
    if (dialog.open) {
      codePane.focus({ preventScroll: true });
      showLine(line);
    } else jumpToLine(line);
  }

  section.append(header);
  return {host, section, showLine, goToLine};
}

function enableSceneTilt(viewport, board) {
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let frame, pointer;
  viewport.addEventListener('pointermove', event => {
    if (reduced.matches || event.pointerType === 'touch') return;
    pointer = event;
    if (!frame) frame = requestAnimationFrame(tilt);
  });
  function tilt() {
    frame = null;
    const event = pointer;
    const rect = viewport.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const clamp = value => Math.max(0, Math.min(1, value));
    const x = clamp((event.clientX - rect.left) / rect.width);
    const y = clamp((event.clientY - rect.top) / rect.height);
    board.style.setProperty('--scene-x', (14 - y * 12) + 'deg');
    board.style.setProperty('--scene-y', ((x - .5) * 18) + 'deg');
  }
  viewport.addEventListener('pointerleave', () => {
    cancelAnimationFrame(frame);
    frame = null;
    board.style.removeProperty('--scene-x');
    board.style.removeProperty('--scene-y');
  });
}

function buildAnalysisScene(lines, highlightLine, jumpToLine, code) {
  const defaultInput = '7, 2, 5, 8, 3';
  const stages = [
    { name: 'Check pairs', line: lines.pairs },
    { name: 'Grow the list', line: lines.growth },
    { name: 'Sort the list', line: lines.sort }
  ];
  const {host, section, showLine, goToLine} = buildSceneShell('Pair analysis in 3D', code, highlightLine, jumpToLine);
  const make = sceneElement;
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
  const scrubLabel = make('label', 'scene-timeline');
  const scrubText = make('span', 'scene-timeline-label', 'Timeline');
  const scrub = make('input', 'scene-scrub');
  scrub.type = 'range';
  scrub.min = '0';
  scrub.step = '1';
  scrubLabel.append(scrubText, scrub);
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
  section.append(sample, controls, transport, scrubLabel, viewport, status, tray);
  let active = 0;
  let cursor = 0;
  let timer = null;
  let pairs = [], kept = [], ascending = [], tiles = [];
  const buttons = stages.map(({ name, line }, index) => {
    const button = make('button', 'scene-stage', name);
    button.type = 'button';
    button.addEventListener('click', () => {
      pause();
      seek(index === 0 ? 0 : pairs.length + Number(index === 2));
    });
    button.addEventListener('pointerenter', () => showLine(line));
    button.addEventListener('pointerleave', () => showLine(currentLine()));
    button.addEventListener('focus', () => showLine(line));
    button.addEventListener('blur', () => showLine(currentLine()));
    controls.append(button);
    return button;
  });
  const sourceButton = make('button', 'button button-small scene-source');
  sourceButton.type = 'button';
  sourceButton.addEventListener('click', () => goToLine(currentLine()));
  section.append(sourceButton);

  function createTile(pair, index) {
    const tile = make('button', 'scene-tile');
    tile.type = 'button';
    tile.append(make('small', 'scene-operation', pair.left + ' + ' + pair.right),
      make('strong', 'scene-value', pair.total));
    tile.addEventListener('pointerenter', () => showLine(tileLine(pair)));
    tile.addEventListener('pointerleave', () => showLine(currentLine()));
    tile.addEventListener('focus', () => showLine(tileLine(pair)));
    tile.addEventListener('blur', () => showLine(currentLine()));
    tile.addEventListener('click', () => goToLine(tileLine(pair)));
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
    scrub.max = String(pairs.length + 1);
    seek(0);
  }

  function currentLine() {
    if (active !== 1) return stages[active].line;
    return kept.includes(pairs[cursor - 1]) ? lines.growth : lines.filter;
  }

  function seek(position) {
    cursor = Math.min(position, pairs.length);
    select(position === 0 ? 0 : position > pairs.length ? 2 : 1);
    showLine(currentLine());
  }

  scrub.addEventListener('input', () => {
    pause();
    seek(Number(scrub.value));
  });

  function pause() {
    clearInterval(timer);
    timer = null;
    play.textContent = 'Play';
  }

  function advance() {
    if (active === 2) return;
    seek(cursor + 1);
    if (active === 2) pause();
  }

  play.addEventListener('click', () => {
    if (timer !== null) { pause(); return; }
    if (active === 2) seek(0);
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
    scrub.value = String(index === 2 ? pairs.length + 1 : cursor);
    const frame = index === 0 ? 'Start' : index === 2 ? 'Sorted' : 'Pair ' + cursor + ' of ' + pairs.length;
    scrubText.textContent = 'Timeline · ' + frame;
    scrub.setAttribute('aria-valuetext', frame);
    sourceButton.textContent = 'Go to line ' + currentLine();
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

  enableSceneTilt(viewport, board);
  reset(defaultInput.split(',').map(Number));
  return host;
}
