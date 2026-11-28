import { expect, type Page } from '@playwright/test'

export const ACCOUNTS = {
  guest: { email: 'guest@example.com', password: 'Guest@12345' },
  guest2: { email: 'guest2@example.com', password: 'Guest@12345' },
  hotel: { email: 'owner1@example.com', password: 'Hotel@12345' },
  admin: { email: 'admin@example.com', password: 'Admin@12345' },
} as const

export async function signIn(page: Page, email: string, password: string) {
  await page.goto('/signin')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL((url) => !url.pathname.startsWith('/signin'))
}

export async function attachErrorCollector(page: Page) {
  const errors: string[] = []
  page.on('pageerror', (err) => errors.push(`pageerror: ${err.message}`))
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const text = msg.text()
      // Ignore expected anonymous bootstrap POST /auth/refresh 401 on first visit before sign-in
      if (text.includes('401 (Unauthorized)')) return
      errors.push(`console.error: ${text}`)
    }
  })
  page.on('response', (res) => {
    if (res.status() >= 500) {
      errors.push(`http ${res.status()}: ${res.url()}`)
    }
  })
  return errors
}

export async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(() => {
    return document.documentElement.scrollWidth - document.documentElement.clientWidth
  })
  expect(overflow).toBeLessThanOrEqual(2)
}
