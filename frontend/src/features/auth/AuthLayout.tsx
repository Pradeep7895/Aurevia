import type { ReactNode } from 'react'

import { Logo } from '@/app/PublicLayout'
import { ThemeToggle } from '@/components/theme-toggle'

const PANEL_PHOTO =
  'https://images.unsplash.com/photo-1611892440504-42a792e24d32?auto=format&fit=crop&w=1600&q=75'

export function AuthLayout({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: ReactNode
  children: ReactNode
}) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1fr]">
      <div className="flex flex-col">
        <div className="flex h-16 items-center justify-between px-4 sm:px-8 lg:px-12">
          <Logo />
          <ThemeToggle />
        </div>
        <main id="main" className="flex flex-1 items-center px-4 pt-6 pb-16 sm:px-8 lg:px-12">
          <div className="mx-auto w-full max-w-sm">
            <h1 className="font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight">
              {title}
            </h1>
            {subtitle ? <p className="text-muted-foreground mt-3">{subtitle}</p> : null}
            <div className="mt-8">{children}</div>
          </div>
        </main>
      </div>
      <div className="hidden p-3 lg:block">
        <img
          src={PANEL_PHOTO}
          alt="Hotel room with a made bed and soft daylight"
          className="size-full rounded-xl object-cover"
        />
      </div>
    </div>
  )
}
