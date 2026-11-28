import type { ReactNode } from 'react'

import { Logo } from '@/app/PublicLayout'
import { ThemeToggle } from '@/components/theme-toggle'

const BACKGROUND_PHOTO =
  'https://images.unsplash.com/photo-1611892440504-42a792e24d32?auto=format&fit=crop&w=2400&q=75'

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
    <div className="relative isolate min-h-dvh bg-[#09201D]">
      {/* Fixed so long forms (sign-up) scroll over a still photograph */}
      <img
        src={BACKGROUND_PHOTO}
        alt=""
        fetchPriority="high"
        className="fixed inset-0 -z-10 size-full object-cover"
      />
      <div className="fixed inset-0 -z-10 bg-[#09201D]/30 dark:bg-[#09201D]/60" />

      <main
        id="main"
        className="mx-auto flex min-h-dvh w-full max-w-[1320px] items-center justify-center px-4 py-10 sm:px-8 lg:justify-end lg:px-12"
      >
        <div className="bg-card/95 w-full max-w-[440px] rounded-2xl border p-6 shadow-[0_24px_60px_rgba(9,32,29,0.28)] backdrop-blur-sm sm:p-10">
          <div className="flex items-center justify-between">
            <Logo />
            <ThemeToggle />
          </div>
          <h1 className="mt-10 font-[family-name:var(--font-display)] text-4xl font-normal tracking-tight">
            {title}
          </h1>
          {subtitle ? <p className="text-muted-foreground mt-3">{subtitle}</p> : null}
          <div className="mt-8">{children}</div>
        </div>
      </main>
    </div>
  )
}
