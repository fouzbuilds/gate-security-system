import chromium from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';
const browser = await puppeteer.launch({ args: [...chromium.args, '--no-sandbox'], executablePath: await chromium.executablePath(), headless: 'shell', defaultViewport: { width: 1440, height: 900 } });
const page = await browser.newPage();
const problems = [], checks = [];
const ignore = (u) => u.includes('/video_feed') || u.includes('/api/snapshot');
page.on('console', m => { if (['error', 'warning'].includes(m.type())) problems.push('console.' + m.type() + ': ' + m.text()); });
page.on('pageerror', e => problems.push('pageerror: ' + e.message));
page.on('requestfailed', r => { if (!ignore(r.url())) problems.push('requestfailed: ' + r.url()); });
page.on('response', r => { if (r.status() >= 400 && !ignore(r.url())) problems.push('http ' + r.status() + ' ' + r.url()); });
const ok = (name, cond, extra = '') => { checks.push([cond ? 'PASS' : 'FAIL', name, extra]); };
const sel = (el) => el.evaluate(e => { e.focus(); e.select(); });
const wait = (ms) => new Promise(r => setTimeout(r, ms));
// spy on Web Audio so we can prove each kind of click makes its own sound
await page.evaluateOnNewDocument(() => {
  window.__audio = [];
  const P = () => ({ value: 0, setValueAtTime() {}, exponentialRampToValueAtTime() {}, linearRampToValueAtTime() {} });
  window.AudioContext = class {
    constructor() { this.currentTime = 0; this.state = 'running'; this.sampleRate = 44100; this.destination = {}; }
    resume() {} createGain() { return { gain: P(), connect() {} }; } createDynamicsCompressor() { return { connect() {} }; }
    createBiquadFilter() { return { frequency: P(), Q: P(), connect() {} }; }
    createBuffer(c, n) { return { getChannelData: () => new Float32Array(n) }; }
    createBufferSource() { return { connect() {}, start() { window.__audio.push({ k: 'noise' }); } }; }
    createOscillator() { const o = { type: 'sine', frequency: { setValueAtTime(v) { o.f0 = v; }, exponentialRampToValueAtTime() {} }, connect() {}, start() { window.__audio.push({ k: 'osc', f: Math.round(o.f0), t: o.type }); }, stop() {} }; return o; }
  };
  localStorage.setItem('ugv_fx', 'full');
  window.print = () => { window.__printed = (window.__printed || 0) + 1; };
});
const sig = async (fn) => { await page.evaluate(() => { window.__audio = []; }); await fn(); await wait(150); return (await page.evaluate(() => window.__audio.filter(a => a.k === 'osc').map(a => a.f))).join(','); };
const clickText = async (sel, text) => { const h = await page.evaluateHandle((sel, text) => [...document.querySelectorAll(sel)].find(e => e.textContent.trim().includes(text)), sel, text); const el = h.asElement(); if (!el) throw new Error('not found: ' + sel + ' ' + text); await el.click(); };
const go = async (r, ms = 1300) => { await page.evaluate((r) => { location.hash = '#/' + r; }, r); await wait(ms); };
const toastText = () => page.$$eval('.toast', e => e.map(x => x.textContent));

// ---------- sign in ----------
await page.goto('http://127.0.0.1:8123/', { waitUntil: 'networkidle0' });
await page.type('input[name=username]', 'admin'); await page.type('input[name=password]', 'admin123'); await page.click('button[type=submit]');
await page.waitForFunction(() => document.querySelector('.login-card h1')?.textContent.includes('new password'));
await wait(400);
let ins = await page.$$('.login-card input'); await ins[0].type('admin123'); await ins[1].type('short'); await ins[2].type('short'); await page.click('button[type=submit]'); await wait(600);
ok('weak new password is refused with a clear message', (await page.$eval('.err-text', e => e.textContent)).includes('8 characters'));
await sel(ins[1]); await ins[1].type('Admin#Pass1'); await sel(ins[2]); await ins[2].type('Admin#Pass1'); await page.click('button[type=submit]');
await page.waitForSelector('.shell'); await wait(1200);

// ---------- live gate ----------
await go('live', 1500);
ok('latest vehicle card shows no stray "null"', !(await page.$eval('.live-grid', e => e.textContent)).includes('null'));
ok('verdict box is shown', await page.$('.verdict') !== null);
ok('entries and exits are in separate columns', (await page.$$('.io-col')).length === 2);
const live = await page.$eval('.live-grid', e => e.textContent);
ok('camera problem / test-video banners are not shown when idle', !live.includes('Camera problem'));
// correct the latest event: RIP-778 -> registered plate
await clickText('button', 'Correct plate / type'); await page.waitForSelector('.modal');
const plateIn = await page.$('.modal input'); await sel(plateIn); await plateIn.type('lea 4521');
await clickText('.modal button', 'Save correction'); await wait(900);
ok('guard/admin correction re-matches the vehicle', (await toastText()).some(t => t.includes('Bilal Sample')), JSON.stringify(await toastText()));
await wait(500);
ok('verdict turned green after correction', await page.$eval('.verdict', e => e.classList.contains('ok')));
// decision
await clickText('.decide button', 'Allow'); await wait(900);
ok('decision is recorded and shown', (await page.$eval('.decision-note', e => e.textContent)).includes('Allowed'));

// ---------- records: add an owner with a hostile name (XSS) ----------
await go('records', 1200);
await clickText('button', 'Add owner'); await page.waitForSelector('.modal');
const f = await page.$$('.modal .form-grid input');
await f[0].type('<img src=x onerror="window.__xss=1">Mr X'); await f[1].type('x-77'); await f[2].type('<script>window.__xss=2</script>');
const vi = await page.$$('.modal .veh-edit input'); await vi[0].type('xss 7777'); await vi[1].type('Toyota "Corolla"');
await clickText('.modal button', 'Create owner'); await wait(1100);
ok('owner created via the form', (await page.$eval('table.tbl', e => e.textContent)).includes('XSS-7777'));
ok('hostile text is shown as plain text, never executed', (await page.evaluate(() => window.__xss)) === undefined && (await page.$eval('table.tbl', e => e.textContent)).includes('<img src=x'));
// duplicate plate -> friendly error, nothing saved
await clickText('button', 'Add owner'); await page.waitForSelector('.modal');
const f2 = await page.$$('.modal .form-grid input'); await f2[0].type('Dup Person'); await f2[1].type('d-1'); await f2[2].type('Law');
const v2 = await page.$$('.modal .veh-edit input'); await v2[0].type('xss-7777'); await clickText('.modal button', 'Create owner'); await wait(700);
ok('duplicate plate shows a clear error inside the dialog', (await page.$eval('.modal .err-text', e => e.textContent)).includes('already registered'));
await clickText('.modal button', 'Cancel'); await wait(400);
// edit + deactivate
await page.type('input[placeholder^="Search name"]', 'XSS-7777'); await wait(700);
await clickText('table button', 'Edit'); await page.waitForSelector('.modal'); await wait(300);
const dept = (await page.$$('.modal .form-grid input'))[2]; await sel(dept); await dept.type('Physics');
await clickText('.modal button', 'Save owner details'); await wait(900);
ok('owner edit saved', (await page.$eval('table.tbl', e => e.textContent)).includes('Physics'));
await clickText('table button', 'Deactivate'); await wait(900);
ok('deactivate works', (await page.$eval('table.tbl', e => e.textContent)).includes('Deactivated'));

// ---------- search ----------
await go('search', 900);
await page.type('input[aria-label=Search]', '7777'); await wait(900);
ok('partial plate search finds the owner', (await page.$eval('.results', e => e.textContent)).includes('Mr X'));
await clickText('.results button', 'XSS-7777'); await page.waitForSelector('.modal'); await wait(700);
ok('vehicle dialog says the vehicle is not approved (owner deactivated)', (await page.$eval('.modal', e => e.textContent)).includes('deactivated'));
await page.keyboard.press('Escape'); await wait(500);

// ---------- reports ----------
await go('reports', 1500);
ok('report shows totals', (await page.$$eval('.stat-row .kpi', e => e.length)) === 7);
await clickText('button', 'Print / Save as PDF'); await wait(300);
ok('print view is built and print() is called', (await page.evaluate(() => window.__printed)) === 1 && (await page.$$eval('#print-area tbody tr', e => e.length)) >= 1);
const csvHref = await page.evaluate(() => fetch('/api/reports/activity.csv?period=day', { headers: { 'X-UGV': '1' } }).then(r => r.text()));
ok('csv endpoint answers for the signed-in browser', csvHref.replace(/^\ufeff/, '').startsWith('Date,Time'));

// ---------- users ----------
await go('users', 1000);
await clickText('button', 'Add user'); await page.waitForSelector('.modal');
const ui = await page.$$('.modal input'); await ui[0].type('guard.ali'); await ui[1].type('Temp#Pass1');
await clickText('.modal button', 'Create user'); await wait(900);
ok('guard created', (await page.$eval('table.tbl', e => e.textContent)).includes('guard.ali'));

// ---------- settings ----------
await go('settings', 1300);
const cam = await page.$('input[placeholder^="rtsp"]'); await cam.type('ftp://nope'); await clickText('button', 'Save camera'); await wait(700);
ok('invalid camera link is refused', (await toastText()).some(t => t.includes('rtsp://')), JSON.stringify(await toastText()));
await sel(cam); await cam.type('rtsp://u:p@10.0.0.9:554/s1'); await clickText('button', 'Save camera'); await wait(700);
ok('valid camera link is saved', (await toastText()).some(t => t.includes('Camera saved')));
await sel(cam); await page.keyboard.press('Backspace'); await clickText('button', 'Save camera'); await wait(500);
await clickText('button', 'Load demo data'); await wait(900);
ok('demo data can be loaded from Settings', (await page.$eval('.set-grid', e => e.textContent)).includes('demo owners'));

// ---------- different clicks make different sounds ----------
await go('live', 1200);
const sounds = {};
sounds.primary = await sig(() => clickText('.decide button', 'Allow'));
sounds.refuse = await sig(() => clickText('.decide button', 'Refuse'));
sounds.nav = await sig(() => page.click('.nav-item[data-r=events]'));
await wait(900);
sounds.tab = await sig(async () => { await go('alerts', 800); await page.click('.seg button:nth-child(3)'); });
await go('live', 1200);
sounds.plain = await sig(() => clickText('button', 'Correct plate / type'));
await page.keyboard.press('Escape'); await wait(400);
console.log('sound signatures:', JSON.stringify(sounds));
ok('primary, danger and navigation clicks sound different', new Set([sounds.primary, sounds.refuse, sounds.nav]).size === 3);
ok('every sound type produced audio', Object.values(sounds).every(v => v.length > 0));

// ---------- liquid effects ----------
await go('live', 800);
await page.mouse.move(200, 300); for (let i = 0; i < 25; i++) { await page.mouse.move(200 + i * 22, 300 + Math.sin(i / 3) * 40); await wait(16); }
const painted = await page.evaluate(() => { const c = document.getElementById('fx'), x = c.getContext('2d'); const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4 * 7) if (d[i] > 0) n++; return n; });
ok('liquid cursor trail draws on the canvas', painted > 50, 'pixels=' + painted);
await page.screenshot({ path: '/tmp/bt/shot_trail.png' });
await wait(1600);
const idle = await page.evaluate(() => { const c = document.getElementById('fx'), x = c.getContext('2d'); const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4 * 7) if (d[i] > 0) n++; return n; });
ok('trail fades and the effect goes to sleep when the mouse stops', idle === 0, 'pixels=' + idle);
await page.click('.nav-item[data-r=alerts]');
ok('click makes a splash ripple inside the button', (await page.$('.nav-item .ripple')) !== null);

// ---------- dark theme ----------
await page.click('#theme-btn'); await wait(700);
await go('live', 900); await page.screenshot({ path: '/tmp/bt/shot_dark_live.png' });
await go('settings', 900); await page.screenshot({ path: '/tmp/bt/shot_dark_settings.png' });
await page.click('#theme-btn'); await wait(300);

// ---------- responsive ----------
await page.setViewport({ width: 1024, height: 768 }); await go('live', 900); await page.screenshot({ path: '/tmp/bt/shot_tablet.png' });
await page.setViewport({ width: 390, height: 844, isMobile: true, hasTouch: true }); await go('live', 1000); await page.screenshot({ path: '/tmp/bt/shot_mobile.png' });
const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
ok('no sideways scrolling on a phone', overflow <= 1, 'overflow=' + overflow);
await page.setViewport({ width: 1440, height: 900, isMobile: false, hasTouch: false }); await wait(500);

// ---------- sign out, then sign in as a guard ----------
await clickText('.nav-foot button', 'Sign out'); await page.waitForSelector('.login-card'); await wait(500);
await page.type('input[name=username]', 'guard.ali'); await page.type('input[name=password]', 'Temp#Pass1'); await page.click('button[type=submit]');
await page.waitForFunction(() => document.querySelector('.login-card h1')?.textContent.includes('new password'));
await wait(400);
ins = await page.$$('.login-card input'); await ins[0].type('Temp#Pass1'); await ins[1].type('Guard#Pass2'); await ins[2].type('Guard#Pass2'); await page.click('button[type=submit]');
try { await page.waitForSelector('.shell', { timeout: 8000 }); } catch (e) { console.log('GUARD LOGIN STUCK:', await page.evaluate(() => document.body.innerText.slice(0, 400)), JSON.stringify(problems.slice(-5))); await page.screenshot({ path: '/tmp/bt/shot_stuck.png' }); process.exit(1); }
await wait(1200);
const navItems = await page.$$eval('.nav-item', e => e.map(x => x.dataset.r));
console.log('guard nav:', navItems.join(','));
ok('guard sees only guard screens', navItems.join(',') === 'live,alerts,events,search,reports');
await go('settings', 800);
ok('guard cannot open an admin screen by typing the address', (await page.evaluate(() => location.hash)) === '#/live');
ok('guard live screen loads with the demo vehicle data', (await page.$eval('.live-grid', e => e.textContent)).includes('Latest vehicle'));
await go('search', 600); await page.type('input[aria-label=Search]', 'demo'); await wait(900);
const gtxt = await page.$eval('.results', e => e.textContent);
ok('guard search shows owners but no contact numbers', gtxt.includes('Demo') && !/\d{4}-\d{7}/.test(gtxt));
await page.screenshot({ path: '/tmp/bt/shot_guard_search.png' });

// ---------- an unattended screen is signed out ----------
await page.evaluate(() => { const real = Date.now.bind(Date); Date.now = () => real() + 20 * 60000; });
await wait(17000);
ok('an unattended screen is signed out after the idle time', (await page.$('.login-card')) !== null && (await page.$eval('.err-text', e => e.textContent)).includes('Signed out after'));

console.log(checks.map(c => c.join(' | ')).join('\n'));
console.log('FAILED:', checks.filter(c => c[0] === 'FAIL').length, 'of', checks.length);
console.log('problems:', JSON.stringify(problems, null, 1));
await browser.close();
