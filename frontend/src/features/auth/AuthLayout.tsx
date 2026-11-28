import { CheckCircle2 } from 'lucide-react'
import type { ReactNode } from 'react'

import { Logo } from '@/app/PublicLayout'
import { ThemeToggle } from '@/components/theme-toggle'
import { BRAND } from '@/lib/brand'

const POINTS = [
  'Floor-wise and meal-plan pricing, shown upfront',
  'Instant confirmation the moment you pay',
  'Reviews only from guests who actually stayed',
]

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
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <aside className="relative hidden overflow-hidden lg:block">
        <img
          src="https://picsum.photos/seed/hms-auth-lobby/1400/1800"
          alt=""
          className="absolute inset-0 size-full object-cover"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-950/40 to-slate-950/10" />
        <div className="relative flex h-full flex-col justify-end p-12 text-white">
          <p className="mb-3 text-xs font-semibold tracking-[0.18em] uppercase text-brand-gold">
            {BRAND.name}
          </p>
          <h2 className="max-w-md text-3xl font-bold tracking-tight text-balance">
            {BRAND.tagline}
          </h2>
          <p className="mt-2 max-w-md text-sm text-white/80">{BRAND.products.stays.tagline}</p>
          <ul className="mt-6 grid gap-3 text-white/85">
            {POINTS.map((p) => (
              <li key={p} className="flex items-center gap-2 text-sm">
                <CheckCircle2 className="size-4 text-brand-gold" /> {p}
              </li>
            ))}
          </ul>
        </div>
      </aside>
      <div className="flex flex-col">
        <div className="flex items-center justify-between p-4 sm:p-6">
          <Logo />
          <ThemeToggle />
        </div>
        <main id="main" className="flex flex-1 items-center justify-center px-4 pb-12 sm:px-6">
          <div className="w-full max-w-md">
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            {subtitle ? <p className="text-muted-foreground mt-2 text-sm">{subtitle}</p> : null}
            <div className="mt-8">{children}</div>
          </div>
        </main>
      </div>
    </div>
  )
}
