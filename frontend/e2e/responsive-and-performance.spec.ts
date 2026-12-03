import { expect, test } from '@playwright/test'
import { ACCOUNTS, assertNoHorizontalOverflow, attachErrorCollector, signIn } from './helpers'

const VIEWPORTS = [
  { name: 'mobile-375', width: 375, height: 812 },
  { name: 'tablet-768', width: 768, height: 1024 },
  { name: 'desktop-1440', width: 1440, height: 900 },
  { name: 'zoom-50-2560', width: 2560, height: 1440 },
  { name: 'zoom-25-3840', width: 3840, height: 2160 },
]

test.describe('Phase 7 - Responsive UI & Browser Zoom E2E', () => {
  for (const vp of VIEWPORTS) {
    test(`public guest routes scale cleanly without overflow at ${vp.name}`, async ({ page }) => {
      await page.setViewportSize({ width: vp.width, height: vp.height })
      const errors = await attachErrorCollector(page)

      await page.goto('/')
      await expect(
        page.getByRole('heading', { name: 'Stays near you, booked in minutes.' }),
      ).toBeVisible()
      await assertNoHorizontalOverflow(page)

      // Verify floating capsule navbar proportions and bounding box inside viewport
      const capsule = page.locator('header > div').first()
      const box = await capsule.boundingBox()
      expect(box).not.toBeNull()
      if (box) {
        expect(box.height).toBeGreaterThanOrEqual(40)
        expect(box.height).toBeLessThanOrEqual(56)
        expect(box.x).toBeGreaterThanOrEqual(0)
        expect(box.x + box.width).toBeLessThanOrEqual(vp.width + 1)
      }

      // Verify wide containers expand cleanly past legacy 1280px cap at zoomed-out viewports
      if (vp.width >= 2560) {
        const heroWidth = await page
          .locator('section')
          .first()
          .locator('div.max-w-\\[2200px\\]')
          .first()
          .evaluate((el) => el.getBoundingClientRect().width)
        expect(heroWidth).toBeGreaterThan(1500)
      }

      // Check Search page responsiveness & OpenStreetMap tile rendering on desktop
      const tileUrls: string[] = []
      if (vp.name === 'desktop-1440') {
        page.on('request', (req) => {
          const u = req.url()
          if (u.includes('tile.openstreetmap.org') || u.includes('cartocdn')) tileUrls.push(u)
        })
      }
      await page.goto('/search?place=Jaipur&lat=26.9239&lng=75.8267&rooms=2')
      await expect(page.locator('article').first()).toBeVisible()
      await assertNoHorizontalOverflow(page)
      if (vp.name === 'desktop-1440') {
        await expect.poll(() => tileUrls.length).toBeGreaterThan(0)
        expect(tileUrls.every((u) => u.includes('tile.openstreetmap.org'))).toBe(true)
      }

      expect(errors).toEqual([])
    })
  }

  test('manager dashboard responsive sidebar, capsule header, and mobile sheet work across breakpoints', async ({
    page,
  }) => {
    const errors = await attachErrorCollector(page)
    await signIn(page, ACCOUNTS.hotel.email, ACCOUNTS.hotel.password)

    // Desktop checks
    await page.setViewportSize({ width: 1440, height: 900 })
    await expect(page.locator('aside')).toBeVisible()
    await assertNoHorizontalOverflow(page)

    // Wide zoom-out checks
    await page.setViewportSize({ width: 2560, height: 1440 })
    await assertNoHorizontalOverflow(page)

    // Mobile breakpoint checks: sidebar drawer toggle replaces fixed sidebar
    await page.setViewportSize({ width: 375, height: 812 })
    await expect(page.locator('aside')).toBeHidden()
    const menuBtn = page.getByRole('button', { name: 'Open menu' })
    await expect(menuBtn).toBeVisible()
    await menuBtn.click()
    await expect(page.getByRole('dialog')).toBeVisible()
    await assertNoHorizontalOverflow(page)

    expect(errors).toEqual([])
  })
})
