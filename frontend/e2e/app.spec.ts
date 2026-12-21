import AxeBuilder from '@axe-core/playwright'
import { expect, test } from '@playwright/test'

test('overview shows the estate and the guided path', async ({ page }) => {
  await page.goto('./')
  await expect(page.getByRole('heading', { name: /who needs a drop/i })).toBeVisible()
  await expect(page.getByText('Tanks on telemetry')).toBeVisible()
  await expect(page.getByTestId('estate-map')).toBeVisible()
  await expect(page.getByText('Try it in two minutes')).toBeVisible()
})

test('tanks list and forecast chart', async ({ page }) => {
  await page.goto('./#/tanks')
  await expect(page.getByText(/tanks, most urgent first/)).toBeVisible()
  await expect(page.getByTestId('forecast-chart')).toBeVisible()
  await page.getByRole('combobox', { name: 'Product' }).selectOption('LOX')
  await expect(page.getByText(/tanks, most urgent first/)).toContainText(/\d+ tanks/)
})

test('plan, overrule and ask', async ({ page }) => {
  await page.goto('./#/plan')
  await page.getByRole('button', { name: /^Optimise the next/ }).click()
  await expect(page.getByTestId('route-card').first()).toBeVisible({ timeout: 40_000 })
  await expect(page.getByTestId('gantt')).toBeVisible()
  // overrule the first stop: take it out of the plan, then check the override chip
  const action = page.getByRole('combobox', { name: /^Action for C\d+/ }).first()
  const label = await action.getAttribute('aria-label')
  const cid = label!.replace('Action for ', '')
  await action.selectOption('exclude')
  await expect(page.getByText(`${cid} taken out`)).toBeVisible({ timeout: 40_000 })
  await expect(page.getByRole('button', { name: /Re-optimise/ })).toBeEnabled({ timeout: 40_000 })
  await page.getByRole('button', { name: 'Where is the risk in this plan?' }).click()
  await expect(page.getByTestId('assistant').locator('.bg-frost.whitespace-pre-wrap')).toBeVisible({ timeout: 40_000 })
  // day tabs
  await page.getByRole('tab').nth(1).click()
  await expect(page.getByRole('tab').nth(1)).toHaveAttribute('aria-selected', 'true')
})

test('digital twin scenarios', async ({ page }) => {
  await page.goto('./#/twin')
  await expect(page.getByTestId('twin-table')).toBeVisible()
  await page.getByRole('tab', { name: /surge/i }).click()
  await expect(page.getByTestId('twin-table')).toContainText('Tank run-outs')
})

test('method page shows benchmarks', async ({ page }) => {
  await page.goto('./#/method')
  await expect(page.getByText('Exact check: ALNS vs a proven optimum')).toBeVisible()
  await expect(page.getByText('Optimum matched')).toBeVisible()
})

test('no serious accessibility violations on the overview', async ({ page }) => {
  await page.goto('./')
  await expect(page.getByText('Tanks on telemetry')).toBeVisible()
  const r = await new AxeBuilder({ page }).exclude('.leaflet-container').analyze()
  const serious = r.violations.filter((v) => ['serious', 'critical'].includes(v.impact ?? ''))
  expect(serious.map((v) => v.id)).toEqual([])
})
