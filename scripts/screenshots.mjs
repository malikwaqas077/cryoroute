// Capture README screenshots from the running app. Usage: node scripts/screenshots.mjs <base-url>
import { chromium } from '@playwright/test'

const base = process.argv[2] ?? 'http://127.0.0.1:8513/cryoroute/'
const out = new URL('../docs/screenshots/', import.meta.url).pathname
const browser = await chromium.launch({ executablePath: process.env.PW_CHROME })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1.5 })
const shot = async (name) => { await page.waitForTimeout(1500); await page.screenshot({ path: `${out}${name}.png`, fullPage: true }) }

await page.goto(base)
await page.getByText('Tanks on telemetry').waitFor()
await page.getByRole('button', { name: 'Run both policies' }).click()
await page.getByText('Km per tonne').first().waitFor()
await page.waitForSelector('table')
await shot('01-overview')
await page.goto(base + '#/tanks')
await page.getByTestId('forecast-chart').waitFor()
await shot('02-tanks')
await page.goto(base + '#/plan')
await page.getByTestId('route-card').first().waitFor({ timeout: 60000 })
await shot('03-plan')
await page.goto(base + '#/twin')
await page.getByTestId('twin-table').waitFor()
await shot('04-twin')
await page.goto(base + '#/method')
await page.getByText('Optimum matched').waitFor()
await shot('05-method')
await browser.close()
