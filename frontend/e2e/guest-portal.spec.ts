import { expect, type Page, test } from '@playwright/test'
import { ACCOUNTS, assertNoHorizontalOverflow, attachErrorCollector, signIn } from './helpers'

const mainNav = (page: Page) => page.getByRole('navigation', { name: 'Main' })

function futureISO(daysFromNow: number): string {
  const d = new Date()
  d.setDate(d.getDate() + daysFromNow)
  return d.toISOString().slice(0, 10)
}

test.describe('Phase 4 - Guest Portal E2E', () => {
  test('landing page renders AUREVIA brand, hero, destinations, and zero console errors', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await page.goto('/')

    await expect(page).toHaveTitle(/AUREVIA/)
    await expect(page.getByRole('heading', { level: 1, name: /^Hotels in Goa/ })).toBeVisible()
    await expect(mainNav(page).getByRole('link', { name: 'Find hotels' })).toBeVisible()
    await expect(
      page.locator('header').getByRole('link', { name: 'AUREVIA', exact: true }),
    ).toBeVisible()

    await page.evaluate(() => window.scrollTo(0, 200))
    await assertNoHorizontalOverflow(page)
    expect(errors).toEqual([])
  })

  test('guest login, role-aware logo navigation, search filters, and wishlist flow', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.guest.email, ACCOUNTS.guest.password)
    await expect(page).toHaveURL(/\/$/)

    // Clicking AUREVIA logo stays on guest discovery home
    await mainNav(page).getByRole('link', { name: 'Find hotels' }).click()
    await expect(page).toHaveURL(/\/search/)
    await page.locator('header').getByRole('link', { name: 'AUREVIA', exact: true }).click()
    await expect(page).toHaveURL(/\/$/)

    // Destination search from the HomePage city tiles -> Jaipur
    const ci = futureISO(24)
    const co = futureISO(26)
    await page.goto(`/search?place=Jaipur&lat=26.9239&lng=75.8267&ci=${ci}&co=${co}&rooms=2`)

    // Wait for search results cards to appear
    const cards = page.locator('article')
    await expect(cards.first()).toBeVisible()

    // Test wishlist toggle on first card and verify in /wishlist
    const saveBtn = page
      .getByRole('button', { name: /Save to wishlist|Remove from wishlist/ })
      .first()
    const initiallySaved = (await saveBtn.getAttribute('aria-pressed')) === 'true'
    if (!initiallySaved) {
      await saveBtn.click()
      await expect(saveBtn).toHaveAttribute('aria-pressed', 'true')
    }

    await page.goto('/wishlist')
    await expect(page.getByRole('heading', { name: 'Wishlist' })).toBeVisible()
    await expect(page.locator('article').first()).toBeVisible()

    // Clean up wishlist if we added it during the test
    if (!initiallySaved) {
      await page
        .getByRole('button', { name: /^Remove / })
        .first()
        .click()
    }
    expect(errors).toEqual([])
  })

  test('full guest booking flow: select room -> checkout -> mock pay -> downloads -> cancel', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.guest.email, ACCOUNTS.guest.password)

    const ci = futureISO(27)
    const co = futureISO(29)
    await page.goto(`/search?place=Jaipur&lat=26.9239&lng=75.8267&ci=${ci}&co=${co}&rooms=2`)

    // Open first available hotel listing
    const firstHotelLink = page.locator('article h3 a').first()
    await expect(firstHotelLink).toBeVisible()
    await firstHotelLink.click()
    await expect(page).toHaveURL(/\/hotels\//)

    // Pick first enabled PriceCell in RoomPicker
    const enabledPriceBtn = page
      .locator('table button:not([disabled])')
      .filter({ hasText: '₹' })
      .first()
    await expect(enabledPriceBtn).toBeVisible()
    await enabledPriceBtn.click()

    // Wait for Reserve button to enable after quote loads, then proceed to checkout
    const reserveBtn = page.getByRole('button', { name: 'Reserve' }).first()
    await expect(reserveBtn).toBeEnabled()
    await reserveBtn.click()
    await expect(page).toHaveURL(/\/checkout/)

    // Ensure guest details phone is filled (if null in seed account)
    const phoneInput = page.getByLabel('Phone')
    if (!(await phoneInput.inputValue())) {
      await phoneInput.fill('9876543210')
    }

    // Agree to hotel house rules & policy checkbox
    await page.getByLabel('I agree to the hotel’s house rules and the cancellation policy.').click()

    // Submit checkout -> opens MockPaymentDialog -> click Pay (test)
    await page.locator('button[type="submit"]').click()
    const mockPayBtn = page.getByRole('button', { name: /Pay \(test\)/i })
    await expect(mockPayBtn).toBeVisible()
    await mockPayBtn.click()

    // Redirects to BookingDetailPage with confirmation banner
    await expect(page).toHaveURL(/\/bookings\/HMS-[A-Z0-9]+/)
    await expect(page.getByText(/You’re booked!/)).toBeVisible()

    // Verify Voucher PDF, Invoice PDF, and Calendar ICS downloads
    const voucherDl = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Voucher' }).click()
    expect((await voucherDl).suggestedFilename()).toMatch(/-voucher\.pdf$/)

    const invoiceDl = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Invoice' }).click()
    expect((await invoiceDl).suggestedFilename()).toMatch(/-invoice\.pdf$/)

    const icsDl = page.waitForEvent('download')
    await page.getByRole('button', { name: 'Add to calendar' }).click()
    expect((await icsDl).suggestedFilename()).toMatch(/\.ics$/)

    // Verify booking appears in My Bookings -> Upcoming
    const bookingUrl = page.url()
    const code = bookingUrl.match(/HMS-[A-Z0-9]+/)?.[0] ?? ''
    await page.goto('/bookings?tab=upcoming')
    await expect(page.getByText(code)).toBeVisible()

    // Clean up by cancelling the booking via UI dialog
    await page.goto(`/bookings/${code}`)
    await page.getByRole('button', { name: 'Cancel booking' }).click()
    await page.getByLabel('Cancellation reason').fill('Automated E2E verification cleanup')
    await page.getByRole('alertdialog').getByRole('button', { name: 'Cancel booking' }).click()
    await expect(page.getByText('Cancelled').first()).toBeVisible()

    expect(errors).toEqual([])
  })

  test('guest profile & assistant routes render cleanly', async ({ page }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.guest.email, ACCOUNTS.guest.password)

    await page.goto('/profile')
    await expect(page.getByRole('heading', { name: /Profile|Account/i })).toBeVisible()

    await page.goto('/assistant')
    await expect(page.getByText('Aurevia Intelligence').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'New chat' })).toBeVisible()

    expect(errors).toEqual([])
  })
})
