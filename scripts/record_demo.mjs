// Record a captioned ~2-minute walkthrough from the running app (Playwright screenshots + ffmpeg).
// Usage: PW_CHROME=/usr/bin/google-chrome node scripts/record_demo.mjs <base-url> <out.mp4>
// Run from frontend/ so @playwright/test resolves.
import { chromium } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

const base = process.argv[2] ?? 'http://127.0.0.1:8513/cryoroute/'
const out = process.argv[3] ?? 'CryoRoute_Demo_Waqas_Ahmad.mp4'
const tmp = join(dirname(out), '_video_tmp')
rmSync(tmp, { recursive: true, force: true })
mkdirSync(tmp, { recursive: true })

const CAP = `([kind, title, sub]) => {
  let el = document.getElementById('cr-cap');
  if (!el) { el = document.createElement('div'); el.id = 'cr-cap'; document.body.appendChild(el); }
  if (kind === 'none') { el.style.display = 'none'; return; }
  if (kind === 'card') {
    el.style.cssText = 'display:flex;position:fixed;inset:0;z-index:99999;background:linear-gradient(135deg,#0b2545,#13315c 60%,#1d6fa3);color:#fff;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:60px;font-family:Inter Variable,Inter,sans-serif';
    el.innerHTML = '<div style="font-family:Space Grotesk Variable,sans-serif;font-size:56px;font-weight:700;margin-bottom:22px">' + title + '</div><div style="font-size:25px;line-height:1.5;max-width:1150px;opacity:.94">' + sub + '</div>';
  } else {
    el.style.cssText = 'display:block;position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99999;width:1180px;background:rgba(11,37,69,.95);color:#fff;padding:16px 26px;border-radius:14px;font-family:Inter Variable,Inter,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.35)';
    el.innerHTML = '<div style="font-size:14px;letter-spacing:.09em;text-transform:uppercase;color:#7fd3ff;margin-bottom:6px">' + title + '</div><div style="font-size:21px;line-height:1.45">' + sub + '</div>';
  }
}`

const browser = await chromium.launch({ executablePath: process.env.PW_CHROME })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const frames = []
async function snap(kind, title, sub, hold) {
  await page.evaluate(`(${CAP})(${JSON.stringify([kind, title, sub])})`)
  await page.waitForTimeout(500)
  const p = join(tmp, `f${String(frames.length).padStart(3, '0')}.png`)
  await page.screenshot({ path: p })
  frames.push([p, hold])
}
const scrollTo = async (y) => { await page.evaluate((v) => window.scrollTo(0, v), y); await page.waitForTimeout(700) }

const twin = await (await fetch(base + 'api/twin/base')).json()
const surge = await (await fetch(base + 'api/twin/surge')).json()
const bench = await (await fetch(base + 'api/benchmarks')).json()
const B = twin.baseline.summary, A = twin.alns.summary
const pct = (a, b) => Math.round(((a - b) / a) * 100)

await page.goto(base)
await page.getByText('Tanks on telemetry').waitFor()
await snap('card', 'CryoRoute', 'Inventory routing, run-out forecasting and a digital twin for bulk industrial-gas deliveries<br><br><span style="font-size:21px">A self-initiated demo by <b>Waqas Ahmad</b> for the University of Manchester × BOC KTP<br>AI &amp; Optimisation Research Engineer (Logistics), ref HUM-032864<br><br>Synthetic customers and telemetry · real UK road distances · not BOC data</span>', 6)
await snap('bar', '1 · The estate this morning', '54 telemetered tanks (LIN, LOX, LAR) across the North West and Yorkshire, 10 tankers, 2 depots. Colour shows how soon each tank\'s P90 forecast reaches safety stock.', 7)
await page.getByRole('button', { name: 'Run both policies' }).click()
await page.locator('table').first().waitFor({ timeout: 60000 })
await page.waitForTimeout(1200)
await snap('bar', '1 · Same morning, two policies', 'CryoRoute against a re-order-point rule with nearest-site routing: fewer, fuller drops and about a quarter lower cost per tonne on day 1.', 7)

await page.goto(base + '#/tanks')
await page.getByTestId('forecast-chart').waitFor()
await page.waitForTimeout(1500)
await snap('bar', '2 · Forecast every tank', 'Weekday profile × smoothed level from 8 weeks of telemetry. The P10–P90 band comes from each tank\'s own errors; the P90 line sets the deadline. Backtest error 13% vs 33% for a 7-day average.', 8)

await page.goto(base + '#/plan')
await page.getByTestId('route-card').first().waitFor({ timeout: 60000 })
await page.waitForTimeout(1500)
await snap('bar', '3 · Plan three days with ALNS', 'Adaptive large neighbourhood search decides who gets a drop, which day, which tanker and how much, within access windows, 13 h shifts, 9 h driving, the 4 h 30 break rule, reloads and rigid-only sites.', 8)
await scrollTo(560)
await snap('bar', '3 · Every decision is explained', 'Each stop says why it is there (e.g. P90 reaches safety stock Tue 05:00) and each tank left out says why: not needed yet, or no feasible slot. Timelines show the tanker day.', 8)
const action = page.getByRole('combobox', { name: /^Action for C\d+/ }).first()
const cid = (await action.getAttribute('aria-label')).replace('Action for ', '')
await action.selectOption('exclude')
await page.getByText(`${cid} taken out`).waitFor({ timeout: 60000 })
await page.getByRole('button', { name: /Re-optimise/ }).waitFor({ state: 'visible' })
await page.waitForFunction(() => !document.body.innerText.includes('Optimising…'), null, { timeout: 60000 })
await scrollTo(0)
await snap('bar', '4 · The planner stays in charge', `Taking ${cid} out of the plan is a hard constraint: CryoRoute re-optimises around the decision in seconds. Pin a stop to a tanker, move it to another day, or put a tanker off the road.`, 8)
await scrollTo(1350)
await page.getByRole('button', { name: 'Where is the risk in this plan?' }).click()
await page.getByTestId('assistant').locator('.whitespace-pre-wrap').nth(1).waitFor({ timeout: 60000 })
await page.waitForTimeout(800)
await snap('bar', '5 · Ask the plan', 'The assistant answers from this plan\'s facts only (Claude when available, rules-based otherwise). It cannot change the plan.', 7)

await page.goto(base + '#/twin')
await page.getByTestId('twin-table').waitFor()
await page.waitForTimeout(1500)
await snap('bar', '6 · Digital twin: 28 days, same random draws', `Hidden true demand, noisy roads, tanker defects. Run-outs ${B.runout_tank_days} → ${A.runout_tank_days} tank-days, cost per tonne £${B.cost_per_tonne} → £${A.cost_per_tonne} (−${pct(B.cost_per_tonne, A.cost_per_tonne)}%), ${pct(B.km, A.km)}% fewer km.`, 9)
await page.getByRole('tab', { name: /surge/i }).click()
await page.waitForTimeout(1500)
await snap('bar', '6 · Stress test: +25% demand surge', `Both policies are hurt, honestly: run-outs ${surge.baseline.summary.runout_tank_days} → ${surge.alns.summary.runout_tank_days}. The forecast lags a sudden surge; feeding in customer production plans is a KTP research step.`, 8)

await page.goto(base + '#/method')
await page.getByText('Optimum matched').waitFor()
await page.waitForTimeout(1200)
await scrollTo(450)
const g = bench.milp_gap
await snap('bar', '7 · Checked against a proven optimum', `On ${g.rows.length} small routing sub-problems solved exactly with HiGHS (MILP), ALNS is ${g.mean_gap_pct.toFixed(2)}% from the optimum on average, in about 0.1 s instead of up to minutes. Limits are listed openly.`, 8)

await snap('card', 'github.com/malikwaqas077/cryoroute', 'Python · FastAPI · ALNS + 2-opt · HiGHS MILP · forecasting · digital twin<br>React · TypeScript · Leaflet · Recharts · pytest · Playwright · Docker · CI<br><br><span style="font-size:21px">Live: waqas-thinkcentre-m91p.tail92ae0.ts.net/cryoroute<br><br>Waqas Ahmad</span>', 6)
await browser.close()

const list = frames.map(([p, d]) => `file '${p}'\nduration ${d}`).join('\n') + `\nfile '${frames.at(-1)[0]}'\n`
writeFileSync(join(tmp, 'list.txt'), list)
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', join(tmp, 'list.txt'),
  '-vf', 'scale=1440:900,format=yuv420p', '-r', '25', '-c:v', 'libx264', '-crf', '20', '-movflags', '+faststart', out])
rmSync(tmp, { recursive: true, force: true })
console.log('wrote', out, frames.reduce((a, [, d]) => a + d, 0), 's')
