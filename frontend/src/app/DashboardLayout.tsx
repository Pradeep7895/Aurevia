import { motion } from 'framer-motion'
import { Menu, type LucideIcon } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router'

import { Logo } from '@/app/PublicLayout'
import { NotificationBell } from '@/components/notification-bell'
import { ThemeToggle } from '@/components/theme-toggle'
import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { UserMenu } from '@/components/user-menu'
import { ChatWidget } from '@/features/chat/ChatWidget'
import { BRAND } from '@/lib/brand'
import { useScrolled } from '@/lib/hooks'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

export interface NavEntry {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

function SideNav({ items, onNavigate }: { items: NavEntry[]; onNavigate?: () => void }) {
  return (
    <nav className="grid gap-1" aria-label="Dashboard">
      {items.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
              isActive
                ? 'bg-primary/10 text-primary'
                : 'text-muted-foreground hover:bg-muted hover:text-foreground',
            )
          }
        >
          <Icon className="size-4" />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}

export function DashboardLayout({
  title,
  items,
  banner,
}: {
  title: string
  items: NavEntry[]
  banner?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const scrolled = useScrolled()
  const { pathname } = useLocation()
  const role = useAuthStore((s) => s.user?.role)
  useEffect(() => {
    document.title = `${title} — ${BRAND.name}`
  }, [title])
  return (
    <div className="bg-muted/30 flex min-h-dvh">
      <aside className="bg-background sticky top-0 hidden h-dvh w-64 shrink-0 flex-col gap-6 border-r p-4 lg:flex">
        <div className="px-2 pt-1">
          <Logo />
          <p className="text-brand-gold-muted dark:text-brand-gold mt-1.5 text-[11px] font-semibold tracking-[0.14em] uppercase">
            {title}
          </p>
        </div>
        <SideNav items={items} />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col pt-16">
        <header className="pointer-events-none fixed top-0 right-0 left-0 z-40 px-2.5 pt-2 sm:px-4 sm:pt-2.5 lg:left-64">
          <div
            className={cn(
              'pointer-events-auto flex w-full items-center justify-between gap-2',
              'rounded-full border bg-card/90 backdrop-blur-md transition-[height,padding,background-color,border-color,box-shadow] duration-300 ease-out',
              scrolled
                ? 'h-11 border-border/85 bg-card/95 px-3 shadow-[0_10px_30px_rgba(0,0,0,0.16)] dark:shadow-[0_12px_36px_rgba(0,0,0,0.55)] sm:px-4'
                : 'h-12 border-border/75 px-3.5 shadow-[0_8px_28px_rgba(0,0,0,0.10)] dark:shadow-[0_10px_30px_rgba(0,0,0,0.45)] sm:px-5',
            )}
          >
            <div className="flex items-center gap-2.5 lg:hidden">
              <Sheet open={open} onOpenChange={setOpen}>
                <SheetTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 rounded-full"
                    aria-label="Open menu"
                  >
                    <Menu />
                  </Button>
                </SheetTrigger>
                <SheetContent side="left" className="w-72 p-4">
                  <SheetTitle className="mb-4">{title}</SheetTitle>
                  <SideNav items={items} onNavigate={() => setOpen(false)} />
                </SheetContent>
              </Sheet>
              <Logo compact={scrolled} />
            </div>
            <div className="hidden items-center gap-2 text-sm lg:flex">
              <span className="text-muted-foreground font-medium">{BRAND.name}</span>
              <span className="text-muted-foreground/50">›</span>
              <span className="font-semibold text-foreground">{title}</span>
            </div>
            <div className="flex items-center gap-1 sm:gap-1.5">
              <ThemeToggle />
              <NotificationBell />
              <UserMenu />
            </div>
          </div>
        </header>
        {banner}
        <main id="main" className="mx-auto w-full max-w-[2200px] flex-1 p-4 sm:p-6 lg:p-8">
          <motion.div
            key={pathname}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.3, ease: 'easeOut' }}
          >
            <Outlet />
          </motion.div>
        </main>
        {role === 'hotel' || role === 'admin' ? <ChatWidget /> : null}
      </div>
    </div>
  )
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string
  description?: string
  actions?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {description ? <p className="text-muted-foreground mt-1 text-sm">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  )
}
