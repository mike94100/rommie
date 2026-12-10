import { expect, test } from '@playwright/test'

test('landing page renders', async ({ page }) => {
  await page.goto('/')

  await expect(page).toHaveTitle(/Rommie/)
  await expect(page.getByRole('heading', { name: /Game ROMs/ })).toBeVisible()
})

test('health endpoint responds', async ({ request }) => {
  const response = await request.get('/api/health')

  expect(response.ok()).toBeTruthy()
  const body = await response.json()
  expect(body.status).toBe('ok')
})
