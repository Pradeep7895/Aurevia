import { expect, test } from '@playwright/test'
import {
  ACCOUNTS,
  assertNoHorizontalOverflow,
  attachErrorCollector,
  signIn,
} from './helpers'

test.describe('Phase 5 - Hotel Manager Portal E2E', () => {
  test('manager login, role-aware logo stays in /hotel across refresh, and /admin blocked', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.hotel.email, ACCOUNTS.hotel.password)
    await expect(page).toHaveURL(/\/hotel$/)
    await expect(page.getByRole('heading', { name: 'Today', exact: true })).toBeVisible()
    await expect(page.getByText('Occupancy tonight')).toBeVisible()

    // Navigate to Bookings and click sidebar AUREVIA Logo -> stays on /hotel
    await page.getByRole('link', { name: 'Bookings', exact: true }).click()
    await expect(page).toHaveURL(/\/hotel\/bookings/)
    await page.locator('aside').getByRole('link', { name: 'AUREVIA' }).click()
    await expect(page).toHaveURL(/\/hotel$/)

    // Refresh browser -> session & logo destination stay intact
    await page.reload()
    await expect(page).toHaveURL(/\/hotel$/)
    await page.getByRole('link', { name: 'Bookings', exact: true }).click()
    await page.locator('aside').getByRole('link', { name: 'AUREVIA' }).click()
    await expect(page).toHaveURL(/\/hotel$/)

    // Unauthorized navigation to /admin redirects back to /hotel
    await page.goto('/admin')
    await expect(page).toHaveURL(/\/hotel/)
    await assertNoHorizontalOverflow(page)
    expect(errors).toEqual([])
  })

  test('manager navigates bookings, desk detail, room grid, rates calendar, rooms & property', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.hotel.email, ACCOUNTS.hotel.password)

    // Bookings table + filter dropdown + booking detail desk
    await page.goto('/hotel/bookings')
    await expect(page.getByRole('heading', { name: 'Bookings' })).toBeVisible()

    // Test custom Select dropdown filtering
    await page.getByRole('combobox', { name: 'Status' }).click()
    await page.getByRole('option', { name: 'Confirmed' }).click()
    await page.getByRole('combobox', { name: 'Status' }).click()
    await page.getByRole('option', { name: 'All statuses' }).click()

    const firstRow = page.locator('tbody tr').first()
    if ((await firstRow.count()) > 0) {
      await firstRow.click()
      await expect(page).toHaveURL(/\/hotel\/bookings\/HMS-/)
      await expect(page.getByRole('heading', { name: 'Payment' })).toBeVisible()
    }

    // Room grid
    await page.goto('/hotel/grid')
    await expect(page.getByRole('heading', { name: 'Room grid' })).toBeVisible()
    await page.getByRole('button', { name: 'Next week' }).click()
    await page.getByRole('button', { name: 'Today' }).click()

    // Rates calendar
    await page.goto('/hotel/rates')
    await expect(page.getByRole('heading', { name: 'Rates & availability' })).toBeVisible()

    // Rooms & plans tabs
    await page.goto('/hotel/rooms')
    await expect(page.getByRole('heading', { name: 'Rooms & plans' })).toBeVisible()
    await page.getByRole('tab', { name: 'Rooms & housekeeping' }).click()
    await page.getByRole('tab', { name: 'Floors & add-ons' }).click()
    await expect(page.getByText('Floor bands & premiums')).toBeVisible()

    // Property profile
    await page.goto('/hotel/property')
    await expect(page.getByText('Property profile')).toBeVisible()

    expect(errors).toEqual([])
  })

  test('manager reviews and earnings pages load with CSV report download', async ({ page }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.hotel.email, ACCOUNTS.hotel.password)

    await page.goto('/hotel/reviews')
    await expect(page.getByRole('heading', { name: /Reviews/i })).toBeVisible()

    await page.goto('/hotel/earnings')
    await expect(page.getByRole('heading', { name: 'Earnings' })).toBeVisible()
    await expect(page.getByText('Net to you')).toBeVisible()

    const csvDl = page.waitForEvent('download')
    await page.getByRole('button', { name: 'CSV' }).click()
    expect((await csvDl).suggestedFilename()).toMatch(/^earnings-.*\.csv$/)

    expect(errors).toEqual([])
  })
})
