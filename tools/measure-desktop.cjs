const { spawn, execFileSync } = require('node:child_process');
const { performance } = require('node:perf_hooks');
const { setTimeout: sleep } = require('node:timers/promises');

async function waitFor(check) {
  const deadline = performance.now() + 30000;
  while (performance.now() < deadline) {
    const result = await check();
    if (result) return result;
    await sleep(20);
  }
  throw new Error('Timed out waiting for the Windows workbench');
}

function memory(pid) {
  const script = `
    $tree = Get-CimInstance Win32_Process
    $ids = [Collections.Generic.List[int]]::new()
    $ids.Add(${pid})
    for ($index = 0; $index -lt $ids.Count; $index++) {
      foreach ($row in $tree) {
        if ($row.ParentProcessId -eq $ids[$index] -and !$ids.Contains($row.ProcessId)) { $ids.Add($row.ProcessId) }
      }
    }
    $apps = Get-Process -Id $ids.ToArray() -ErrorAction SilentlyContinue
    [math]::Round(($apps | Measure-Object PrivateMemorySize64 -Sum).Sum / 1MB, 1)
  `;
  return Number(execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], { encoding: 'utf8' }).trim());
}

async function measure() {
  const [exe, profile, port] = process.argv.slice(2);
  const start = performance.now();
  const child = spawn(exe, ['--data-dir', profile], { stdio: 'ignore', windowsHide: true });
  let ws;
  try {
    const target = await waitFor(async () => {
      try {
        const response = await fetch(`http://127.0.0.1:${port}/json/list`);
        return (await response.json()).find(page => page.title.startsWith('ComplexityLens'));
      } catch { return null; }
    });
    ws = new WebSocket(target.webSocketDebuggerUrl);
    await new Promise((resolve, reject) => {
      ws.onopen = resolve;
      ws.onerror = reject;
    });
    let id = 0;
    function evaluate(expression) {
      return new Promise((resolve, reject) => {
        const requestId = ++id;
        ws.onmessage = event => {
          const data = JSON.parse(event.data);
          if (data.id !== requestId) return;
          if (data.error || data.result.exceptionDetails) reject(new Error(expression));
          else resolve(data.result.result.value);
        };
        ws.send(JSON.stringify({ id: requestId, method: 'Runtime.evaluate',
          params: { expression, returnByValue: true } }));
      });
    }
    await waitFor(() => evaluate("typeof state !== 'undefined' && state.key && document.querySelector('#source').value"));
    const ready = performance.now() - start;
    await sleep(4000);
    const idleMiB = memory(child.pid);
    if (!idleMiB) throw new Error('Could not measure app memory');
    if (await evaluate("!!document.querySelector('#quick-check')")) {
      await evaluate("document.querySelector('#quick-check').click()");
      await waitFor(() => evaluate("document.querySelector('#model-tag').textContent === 'STATIC CHECK'"));
    }
    const analysisStart = performance.now();
    await evaluate("document.querySelector('#analyze').click()");
    await waitFor(() => evaluate("document.querySelector('.big-o')?.textContent === 'O(n · m)'"));
    const analysisMs = performance.now() - analysisStart;
    await sleep(500);
    console.log(JSON.stringify({ readyMs: Math.round(ready), idleMiB,
      analysisMs: Math.round(analysisMs), analyzedMiB: memory(child.pid) }));
  } finally {
    ws?.close();
    if (child.pid) execFileSync('taskkill.exe', ['/PID', String(child.pid), '/T', '/F']);
  }
}

measure().catch(error => { console.error(error); process.exitCode = 1; });
