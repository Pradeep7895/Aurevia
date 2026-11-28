import { motion } from 'framer-motion'
import { CheckCircle2 } from 'lucide-react'
import type { ReactNode } from 'react'

import { Logo } from '@/app/PublicLayout'
import { EASE_OUT } from '@/components/reveal'
import { ThemeToggle } from '@/components/theme-toggle'
import { BRAND } from '@/lib/brand'

const PANEL_PHOTO =
  'https://images.unsplash.com/photo-1611892440504-42a792e24d32?auto=format&fit=crop&w=1600&q=75'

const POINTS = [
  'Floor-wise and meal-plan pricing, shown upfront',
  'Instant confirmation the moment you pay',
  'Reviews only from guests who actually stayed',
]

const enter = (delay: number) => ({
  initial: { opacity: 0, y: 14 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.6, delay, ease: EASE_OUT },
})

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
      <aside className="relative hidden overflow-hidden bg-[#09201D] lg:block">
        <img
          src={PANEL_PHOTO}
          alt=""
          className="aurevia-settle absolute inset-0 size-full object-cover opacity-90"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#09201D] via-[#09201D]/55 to-[#09201D]/10" />
        <div className="relative flex h-full flex-col justify-end p-12 text-white xl:p-16">
          <motion.p
            {...enter(0.15)}
            className="text-brand-gold mb-3 text-xs font-semibold tracking-[0.22em] uppercase"
          >
            {BRAND.name}
          </motion.p>
          <motion.h2
            {...enter(0.22)}
            className="max-w-md font-[family-name:var(--font-display)] text-4xl leading-tight font-bold tracking-tight text-balance"
          >
            {BRAND.tagline}
          </motion.h2>
          <motion.p {...enter(0.29)} className="mt-3 max-w-md text-sm text-white/80">
            {BRAND.products.stays.tagline}
          </motion.p>
          <ul className="mt-8 grid gap-3 border-t border-white/15 pt-6 text-white/85">
            {POINTS.map((p, i) => (
              <motion.li
                key={p}
                {...enter(0.38 + i * 0.07)}
                className="flex items-center gap-2.5 text-sm"
              >
                <CheckCircle2 className="text-brand-gold size-4 shrink-0" /> {p}
              </motion.li>
            ))}
          </ul>
        </div>
      </aside>
      <div className="relative isolate flex flex-col overflow-hidden">
        {/* Soft champagne glow so the form side isn't a flat slab */}
        <div className="bg-brand-gold/10 pointer-events-none absolute -top-40 -right-32 -z-10 size-[28rem] rounded-full blur-3xl" />
        <div className="bg-primary/10 pointer-events-none absolute -bottom-48 -left-40 -z-10 size-[26rem] rounded-full blur-3xl" />
        <div className="flex items-center justify-between p-4 sm:p-6">
          <Logo />
          <ThemeToggle />
        </div>
        <main id="main" className="flex flex-1 items-center justify-center px-4 pb-12 sm:px-6">
          <motion.div {...enter(0.05)} className="w-full max-w-md">
            <h1 className="font-[family-name:var(--font-display)] text-3xl font-bold tracking-tight">
              {title}
            </h1>
            {subtitle ? <p className="text-muted-foreground mt-2 text-sm">{subtitle}</p> : null}
            <div className="mt-8">{children}</div>
          </motion.div>
        </main>
      </div>
    </div>
  )
}
