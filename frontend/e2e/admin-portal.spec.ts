import { expect, test } from '@playwright/test'
import { ACCOUNTS, assertNoHorizontalOverflow, attachErrorCollector, signIn } from './helpers'

test.describe('Phase 6 - Super Admin Portal E2E', () => {
  test('admin login, role-aware logo stays in /admin across refresh, and /hotel blocked', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.admin.email, ACCOUNTS.admin.password)
    await expect(page).toHaveURL(/\/admin$/)
    await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible()

    // Click sidebar link -> click AUREVIA logo -> returns to /admin
    await page.getByRole('link', { name: 'Hotels', exact: true }).click()
    await expect(page).toHaveURL(/\/admin\/hotels/)
    await page.locator('aside').getByRole('link', { name: 'AUREVIA' }).click()
    await expect(page).toHaveURL(/\/admin$/)

    // Refresh retains session & logo destination
    await page.reload()
    await expect(page).toHaveURL(/\/admin$/)
    await page.getByRole('link', { name: 'Users', exact: true }).click()
    await page.locator('aside').getByRole('link', { name: 'AUREVIA' }).click()
    await expect(page).toHaveURL(/\/admin$/)

    // Visiting /hotel redirects admin cleanly back to /admin
    await page.goto('/hotel')
    await expect(page).toHaveURL(/\/admin/)
    await assertNoHorizontalOverflow(page)
    expect(errors).toEqual([])
  })

  test('admin manages hotels, bookings, users, payments, moderation, coupons, settings, and audit log', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.admin.email, ACCOUNTS.admin.password)

    // Hotels filter + detail drilldown
    await page.goto('/admin/hotels')
    await expect(page.getByRole('heading', { name: 'Hotels', exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'approved', exact: true }).click()
    const hotelRow = page.locator('tbody tr').first()
    if ((await hotelRow.count()) > 0) {
      await hotelRow.click()
      await expect(page).toHaveURL(/\/admin\/hotels\//)
    }

    // Bookings
    await page.goto('/admin/bookings')
    await expect(page.getByRole('heading', { name: 'Bookings', exact: true })).toBeVisible()

    // Users
    await page.goto('/admin/users')
    await expect(page.getByRole('heading', { name: 'Users', exact: true })).toBeVisible()
    await expect(page.locator('tbody tr').first()).toBeVisible()

    // Payments
    await page.goto('/admin/payments')
    await expect(
      page.getByRole('heading', { name: 'Payments & refunds', exact: true }),
    ).toBeVisible()

    // Moderation
    await page.goto('/admin/moderation')
    await expect(
      page.getByRole('heading', { name: 'Review moderation', exact: true }),
    ).toBeVisible()

    // Coupons
    await page.goto('/admin/coupons')
    await expect(page.getByRole('heading', { name: 'Coupons', exact: true })).toBeVisible()

    // Platform Settings
    await page.goto('/admin/settings')
    await expect(page.getByRole('heading', { name: 'Settings', exact: true })).toBeVisible()
    await expect(page.getByLabel('Default commission (%)')).toBeVisible()
    await expect(page.getByLabel('Room hold at checkout (minutes)')).toBeVisible()

    // Audit log + action filter
    await page.goto('/admin/audit')
    await expect(page.getByRole('heading', { name: 'Audit log', exact: true })).toBeVisible()
    await page.getByLabel('Filter actions').fill('login')
    await page.getByRole('button', { name: 'Filter', exact: true }).click()

    expect(errors).toEqual([])
  })
})
