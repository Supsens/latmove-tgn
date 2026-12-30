import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import { once } from 'node:events';
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { connect } from 'node:net';
import { createRequire } from 'node:module';
import { cpus, release, version } from 'node:os';
import { join, resolve } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';

const project = resolve(process.argv[2]);
const work = resolve(process.argv[3]);
const dashboard = join(project, 'dashboard');
const evidence = join(project, 'docs', 'phase2', 'evidence', 'session-01');
const python = join(project, '.venv', 'Scripts', 'python.exe');
const { chromium } = createRequire(join(dashboard, 'package.json'))('@playwright/test');
const apiPort = 8014;
const webPort = 3004;
const api = `http://127.0.0.1:${apiPort}`;
const web = `http://127.0.0.1:${webPort}`;
const bundle = join(work, 'bundle');
const environment = 'windows-trained-fixture';
const writer = { Authorization: `Bearer ${randomBytes(32).toString('hex')}` };
const reader = { Authorization: `Bearer ${randomBytes(32).toString('hex')}` };
const tolerance = 1e-6;
const readJson = async (path) => JSON.parse(await readFile(path, 'utf8'));
const sha = (bytes) => createHash('sha256').update(bytes).digest('hex');
const apiRunner = fileURLToPath(new URL('./serve-fixture.py', import.meta.url));
let instance = 0;

function child(command, args, cwd, env) {
  const proc = spawn(command, args, { cwd, env, windowsHide: true });
  let output = '';
  const receive = (chunk) => { output += chunk; };
  proc.stdout.on('data', receive);
  proc.stderr.on('data', receive);
  return { proc, done: once(proc, 'close'), output: () => output };
}

function startApi(artifact = bundle, journal = 'stream.sqlite', expectStartup = true) {
  const stopMarker = join(work, `stop-${++instance}`);
  const args = expectStartup ? ['-u', apiRunner, stopMarker] : ['-u', '-m', 'uvicorn',
    'latmove_tgn.api.live_app:create_app', '--factory', '--host', '127.0.0.1', '--port', String(apiPort)];
  const childProcess = child(python, args, project, {
    ...process.env, LATMOVE_BUNDLE: artifact, LATMOVE_JOURNAL: join(work, journal),
    LATMOVE_ENVIRONMENT: environment, LATMOVE_MODE: 'demonstration',
    LATMOVE_WRITE_TOKEN: writer.Authorization.slice(7), LATMOVE_READ_TOKEN: reader.Authorization.slice(7),
    LATMOVE_LATENESS_SECONDS: '2', LATMOVE_CORS_ORIGINS: web,
    OMP_NUM_THREADS: '1', MKL_NUM_THREADS: '1',
  });
  return { ...childProcess, stopMarker };
}

async function poll(fn, limit = 45_000) {
  const stop = performance.now() + limit;
  let last;
  while (performance.now() < stop) {
    try { const result = await fn(); if (result) return result; } catch (error) { last = error; }
    await wait(100);
  }
  throw new Error('verification condition timed out', { cause: last });
}

async function request(path, headers = reader, body) {
  const response = await fetch(api + path, {
    method: body ? 'POST' : 'GET', signal: AbortSignal.timeout(3000),
    headers: body ? { ...headers, 'Content-Type': 'application/json' } : headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  return { status: response.status, data: await response.json() };
}

async function stopApi(service) {
  if (service.proc.exitCode === null) await writeFile(service.stopMarker, 'stop');
  const [code] = await service.done;
  assert.equal(code, 0, service.output());
  assert.match(service.output(), /Application shutdown complete/);
}

async function portListening(port) {
  return new Promise((resolvePort) => {
    const socket = connect(port, '127.0.0.1');
    socket.once('connect', () => { socket.destroy(); resolvePort(true); });
    socket.once('error', () => resolvePort(false));
  });
}

function groups(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const percentile = (p) => sorted[Math.ceil(sorted.length * p) - 1];
  return { count: sorted.length, p50: percentile(.5), p95: percentile(.95), p99: percentile(.99), max: sorted.at(-1) };
}

assert.equal(await portListening(apiPort), false, 'API port already occupied');
assert.equal(await portListening(webPort), false, 'dashboard port already occupied');
await mkdir(work, { recursive: false });
await mkdir(bundle);
for (const file of ['bundle.json', 'export-receipt.json']) {
  await copyFile(join(evidence, 'trained-bundle', file), join(bundle, file));
}
await copyFile(join(project, '.build', 'phase2-evidence', 'tgn-s42-model.pt'), join(bundle, 'model.pt'));
const exportReceipt = await readJson(join(bundle, 'export-receipt.json'));
const manifest = await readJson(join(bundle, 'bundle.json'));
const weights = await readFile(join(bundle, 'model.pt'));
assert.equal(sha(weights), manifest.weights_sha256);
assert.equal(sha(weights), exportReceipt.weights_sha256);
assert.equal(sha(await readFile(join(bundle, 'export-receipt.json'))),
  sha(await readFile(join(project, '.build', 'phase2-evidence', 'cloud-export-receipt.json'))));

for (const kind of ['missing', 'changed']) {
  const candidate = join(work, `${kind}-weights`);
  await mkdir(candidate);
  await copyFile(join(bundle, 'bundle.json'), join(candidate, 'bundle.json'));
  if (kind === 'changed') await writeFile(join(candidate, 'model.pt'), 'deliberate invalid test fixture');
  const trial = startApi(candidate, `${kind}.sqlite`, false);
  trial.proc.stdin.end();
  const [code] = await trial.done;
  assert.notEqual(code, 0);
  assert.match(trial.output(), kind === 'missing' ? /FileNotFoundError.*model\.pt/s : /bundle weight hash mismatch/);
  assert.equal(await portListening(apiPort), false);
}

const expected = await readJson(join(evidence, 'lab-session01', 'decisions.json'));
const fixture = expected.map((row, index) => ({
  schema_version: 'auth-event-v1', environment_id: environment, producer_id: 'sanitized-auth-fixture',
  external_event_id: `record-${row.event_id}`, event_time_us: row.event_time_us,
  timestamp_resolution_us: 1000, clock_provenance: 'recorded-fixture-UTC',
  source_host: row.source_host, destination_host: row.destination_host,
  user: 'fixture-user', authentication_type: 'SSH', logon_type: 'RemoteInteractive',
  outcome: index === 2 ? 'failure' : 'success', connector_version: 'recorded-auth-fixture-v1',
  original_event_ref: `fixture:auth:${row.event_id}`, original_record: `Sanitized recorded authentication record ${row.event_id}`,
}));
await writeFile(join(work, 'fixture.json'), JSON.stringify(fixture, null, 2) + '\n');

const webServer = child(process.execPath,
  [join(dashboard, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '--hostname', '127.0.0.1', '--port', String(webPort)],
  dashboard, process.env);
let service;
let browser;
try {
  const startup = performance.now();
  service = startApi();
  const initialHealth = await poll(async () => (await request('/live/health')).data.ready && (await request('/live/health')).data);
  const initialReadyMs = performance.now() - startup;
  assert.equal(initialHealth.bundle_hash, exportReceipt.bundle_hash);
  assert.equal(initialHealth.processing_sequence, 0);
  assert.equal(initialHealth.warm_up, true);
  assert.equal((await request('/live/health', {})).status, 401);
  assert.equal((await request('/live/events', reader, fixture[0])).status, 401);
  await poll(async () => (await fetch(web + '/live')).ok);
  const stylesheetPaths = async (route) => Array.from((await (await fetch(web + route)).text())
    .matchAll(/rel="stylesheet" href="([^"]+\.css)"/g), (match) => match[1]);
  const liveStyles = await stylesheetPaths('/live');
  const prefetchedStyles = (await stylesheetPaths('/hybrid')).filter((path) => !liveStyles.includes(path));
  assert(liveStyles.length > 0);
  for (const path of [...liveStyles, ...prefetchedStyles]) assert.equal((await fetch(web + path)).status, 200);
  console.log('Ready: verified trained bundle and dashboard; starting recorded replay.');
  browser = await chromium.launch({ channel: 'chrome' });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const applicationIssues = [];
  page.on('pageerror', (error) => applicationIssues.push({ type: 'pageerror', text: String(error) }));
  page.on('console', (message) => {
    if (['warning', 'error'].includes(message.type())) applicationIssues.push({ type: message.type(),
      text: message.text(), url: message.location().url });
  });
  await page.goto(web + '/live');
  assert.equal(page.url(), web + '/live');
  assert.equal(await page.title(), 'Lateral Movement Watch');
  assert.equal(await page.getByRole('heading', { name: 'Live authentication console' }).isVisible(), true);
  await page.evaluate(() => {
    window.fixtureRenderTimes = {};
    new MutationObserver(() => {
      const now = Date.now();
      for (const button of document.querySelectorAll('tbody button')) {
        const id = button.textContent.trim().slice(1);
        window.fixtureRenderTimes[id] ??= now;
      }
    }).observe(document.body, { subtree: true, childList: true });
  });
  await page.getByLabel('API URL').fill(api);
  await page.getByLabel('Read-only token').fill(reader.Authorization.slice(7));
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await page.getByText('DEMONSTRATION · tgn', { exact: true }).waitFor();

  async function post(event, id, duplicate = false) {
    const response = await request('/live/events', writer, event);
    assert.equal(response.status, 202, JSON.stringify(response.data));
    assert.equal(response.data.event_id, id);
    assert.equal(response.data.duplicate, duplicate);
  }
  const launcher = join(project, 'scripts', 'start_local_trained_demo.ps1');
  const packagedFixture = join(project, 'artifacts', 'windows-trained-prototype', 'fixture.json');
  assert.deepEqual(await readJson(packagedFixture), fixture);
  const replay = child('powershell.exe', ['-NoProfile', '-NonInteractive', '-File', launcher, '-Role', 'Replay'],
    project, { ...process.env, LATMOVE_WRITE_TOKEN: writer.Authorization.slice(7) });
  const [replayCode] = await replay.done;
  assert.equal(replayCode, 0, replay.output());
  await page.getByRole('button', { name: '#5', exact: true }).waitFor();
  const original = (await request('/live/decisions')).data;
  let maxAbsoluteScoreError = 0;
  for (const [index, row] of original.entries()) {
    const reference = expected[index];
    for (const key of ['event_id', 'processing_sequence', 'event_time_us', 'source_host', 'destination_host',
      'bundle_hash', 'is_alert', 'evidence_event_ids', 'threshold', 'threshold_semantics', 'warm_up']) {
      assert.deepEqual(row[key], reference[key], key);
    }
    maxAbsoluteScoreError = Math.max(maxAbsoluteScoreError, Math.abs(row.anomaly_score - reference.anomaly_score));
  }
  assert.equal(original.length, expected.length);
  assert(maxAbsoluteScoreError <= tolerance, `hosted replay mismatch: ${maxAbsoluteScoreError}`);
  const alerts = (await request('/live/decisions?alerts_only=true')).data;
  assert.deepEqual(alerts.map((row) => row.event_id), [5]);
  await page.getByRole('button', { name: '#5', exact: true }).click();
  assert.equal(await page.getByText('fixture:auth:5', { exact: true }).isVisible(), true);
  assert.equal(await page.getByText('Alert · warm-up', { exact: true }).isVisible(), true);
  assert.equal(await page.locator('nextjs-portal').count(), 0);
  await page.screenshot({ path: join(work, 'trained-alert-desktop.png'), fullPage: true });

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  await mobile.goto(web + '/live');
  await mobile.getByLabel('Read-only token').fill(reader.Authorization.slice(7));
  await mobile.getByRole('button', { name: 'Connect', exact: true }).click();
  await mobile.getByRole('button', { name: '#5', exact: true }).waitFor();
  await mobile.getByRole('button', { name: '#5', exact: true }).click();
  assert.equal(await mobile.getByText('fixture:auth:5', { exact: true }).isVisible(), true);
  await mobile.screenshot({ path: join(work, 'trained-alert-mobile.png'), fullPage: true });
  await mobile.close();
  await page.getByRole('button', { name: 'Disconnect', exact: true }).click();
  await stopApi(service);
  await writeFile(join(work, 'api-initial.log'), service.output());
  assert.equal(await portListening(apiPort), false);

  const restart = performance.now();
  service = startApi();
  const restored = await poll(async () => (await request('/live/health')).data.ready && (await request('/live/health')).data);
  const restartReadyMs = performance.now() - restart;
  assert.equal(restored.state_epoch, initialHealth.state_epoch);
  assert.equal(restored.processing_sequence, 5);
  for (const [index, event] of fixture.entries()) await post(event, index + 1, true);
  assert.deepEqual((await request('/live/decisions')).data, original);
  assert.deepEqual((await request('/live/decisions?alerts_only=true')).data, alerts);
  assert.deepEqual((await request('/live/decisions?after=4')).data.map((row) => row.event_id), [5]);
  await page.getByRole('button', { name: 'Connect', exact: true }).click();
  await page.getByRole('button', { name: '#5', exact: true }).waitFor();
  assert.equal(await page.getByRole('button', { name: '#5', exact: true }).count(), 1);
  console.log(`Hosted replay score max absolute error: ${maxAbsoluteScoreError}; journal restart is exact.`);

  const originalTimes = await page.evaluate(() => window.fixtureRenderTimes);
  const loadStarted = performance.now();
  for (let index = 0; index < 100; index++) {
    await wait(Math.max(0, loadStarted + index * 100 - performance.now()));
    await post({ ...fixture[index % fixture.length], external_event_id: `timing-${index + 1}`,
      event_time_us: Date.now() * 1000, original_event_ref: `fixture:timing:${index + 1}` }, index + 6);
  }
  await page.getByRole('button', { name: '#105', exact: true }).waitFor();
  const measured = (await request('/live/decisions?after=5')).data;
  const times = await page.evaluate(() => window.fixtureRenderTimes);
  const toRender = (row, visible) => {
    const latency = visible[row.processing_sequence] - row.received_time_us / 1000;
    assert(Number.isFinite(latency) && latency >= 0);
    return latency;
  };
  assert.equal(measured.length, 100);
  const scoring = groups(measured.map((row) => row.scoring_latency_ms));
  const receiveToRender = groups(measured.map((row) => toRender(row, times)));
  assert(scoring.p95 < 250, 'p95 scoring target missed');
  assert(receiveToRender.p95 < 5000, 'p95 browser target missed');
  const nonblockingBrowserDiagnostics = [];
  const unresolved = applicationIssues.filter((issue) => {
    let explanation;
    if (issue.type === 'warning' && prefetchedStyles.some((path) => issue.text.includes(web + path))
        && issue.text.includes('preloaded using link preload but not used')) {
      explanation = 'Next.js prefetches CSS for the linked /hybrid route; both live stylesheets and this asset returned 200.';
    }
    if (issue.type === 'error' && issue.url === web + '/favicon.ico' && issue.text.includes('404')) {
      explanation = 'Optional browser favicon is absent; live route and scripts are unaffected.';
    }
    if (explanation) nonblockingBrowserDiagnostics.push({ ...issue, explanation });
    return !explanation;
  });
  await writeFile(join(work, 'browser-diagnostics.json'), JSON.stringify(applicationIssues, null, 2) + '\n');
  assert.deepEqual(unresolved, []);
  await page.getByRole('button', { name: 'Disconnect', exact: true }).click();
  await page.close();
  const browserVersion = browser.version();
  await browser.close();
  browser = undefined;

  await stopApi(service);
  await writeFile(join(work, 'api-restart.log'), service.output());
  service = undefined;
  webServer.proc.kill();
  await webServer.done;
  await writeFile(join(work, 'dashboard.log'), webServer.output());
  await poll(async () => !(await portListening(apiPort)) && !(await portListening(webPort)));
  assert.equal(sha(await readFile(join(bundle, 'model.pt'))), exportReceipt.weights_sha256);
  const report = { status: 'passed', scope: 'Windows CPU engineering fixture, not production load or efficacy',
    windows: { release: release(), version: version(), cpu: cpus()[0].model, logical_cpus: cpus().length, chrome: browserVersion },
    bundle_hash: exportReceipt.bundle_hash, model_sha256: exportReceipt.weights_sha256,
    training_provenance: manifest.training_provenance, threshold_provenance: manifest.threshold_provenance,
    hosted_reference: 'docs/phase2/evidence/session-01/lab-session01/decisions.json',
    hosted_reference_sha256: sha(await readFile(join(evidence, 'lab-session01', 'decisions.json'))),
    cpu_score_tolerance: tolerance, max_absolute_score_error: maxAbsoluteScoreError,
    exact_event_ids: original.map((row) => row.event_id), exact_alert_ids: alerts.map((row) => row.event_id),
    smoke_scoring_ms: groups(original.map((row) => row.scoring_latency_ms)),
    smoke_receive_to_browser_render_ms: groups(original.map((row) => toRender(row, originalTimes))),
    latency_pilot: { paced_events_per_second: 10, scope: '100 events; frozen 1000-event warm-up remains active',
      scoring_ms: scoring, receive_to_browser_render_ms: receiveToRender, scoring_target_ms: 250, browser_target_ms: 5000,
      browser_measurement: 'server received_time_us to first React DOM row mutation observed by Chromium; shared laptop clock' },
    missing_weights_no_listener: true, changed_weights_no_listener: true, authenticated_health: true, reader_cannot_post: true,
    epoch_preserved: true, duplicate_redelivery_preserved_decisions_and_alerts: true, startup_ms: initialReadyMs,
    restart_ms: restartReadyMs, api_shutdown_clean: true, both_loopback_ports_closed: true,
    desktop_console_unresolved_warnings_and_errors: unresolved,
    desktop_console_nonblocking_diagnostics: nonblockingBrowserDiagnostics,
    desktop_viewport: '1440x900', mobile_viewport: '390x844' };
  await writeFile(join(work, 'verification.json'), JSON.stringify(report, null, 2) + '\n');
  await writeFile(join(work, 'decisions-5.json'), JSON.stringify(original, null, 2) + '\n');
  console.log(JSON.stringify(report, null, 2));
} finally {
  if (browser) await browser.close();
  if (service) {
    try { await stopApi(service); } finally { await writeFile(join(work, 'api-failure-or-exit.log'), service.output()); }
  }
  if (webServer.proc.exitCode === null && !webServer.proc.killed) webServer.proc.kill();
  await webServer.done;
}
