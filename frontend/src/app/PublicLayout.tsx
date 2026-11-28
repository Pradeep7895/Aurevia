import { motion } from 'framer-motion'
import { useEffect } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router'

import { BrandLogo } from '@/components/brand-logo'
import { NotificationBell } from '@/components/notification-bell'
import { ThemeToggle } from '@/components/theme-toggle'
import { Button } from '@/components/ui/button'
import { UserMenu } from '@/components/user-menu'
import { ChatWidget } from '@/features/chat/ChatWidget'
import { BRAND } from '@/lib/brand'
import { useScrolled } from '@/lib/hooks'
import { cn } from '@/lib/utils'
import { homePathFor, useAuthStore } from '@/stores/auth'

function NavItem({ to, children }: { to: string; children: string }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          'relative px-3 py-1 text-sm font-medium transition-colors duration-200 rounded-full select-none',
          isActive
            ? 'text-primary dark:text-brand-gold font-semibold'
            : 'text-muted-foreground hover:text-foreground hover:bg-muted/60',
        )
      }
    >
      {({ isActive }) => (
        <>
          <span className="relative z-10">{children}</span>
          {isActive ? (
            <motion.span
              layoutId="public-navbar-active"
              className="absolute inset-0 rounded-full bg-primary/10 dark:bg-brand-gold/12 border border-primary/20 dark:border-brand-gold/25 -z-0"
              transition={{ type: 'spring', stiffness: 380, damping: 30 }}
            />
          ) : null}
        </>
      )}
    </NavLink>
  )
}

export function Logo({ compact = false }: { compact?: boolean }) {
  const role = useAuthStore((s) => s.user?.role)
  const to = homePathFor(role)

  return (
    <Link
      to={to}
      aria-label={BRAND.name}
      className="group flex items-center font-bold tracking-tight"
    >
      <BrandLogo compact={compact} />
    </Link>
  )
}

export function PublicLayout() {
  const { status, user } = useAuthStore()
  const { pathname } = useLocation()
  const scrolled = useScrolled()
  const isHome = pathname === '/'

  useEffect(() => {
    document.title = BRAND.products.stays.pageTitle
  }, [])

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="fixed -top-full left-4 z-50 rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground shadow-md transition-[top] duration-200 focus:top-3"
      >
        Skip to content
      </a>
      <header className="pointer-events-none fixed top-0 left-0 z-40 w-full px-2.5 pt-2 sm:px-4 sm:pt-2.5">
        <div
          className={cn(
            'pointer-events-auto flex w-full items-center justify-between gap-3 sm:gap-4',
            'rounded-full border bg-card/90 backdrop-blur-md transition-[height,padding,background-color,border-color,box-shadow] duration-300 ease-out',
            scrolled
              ? 'h-11 border-border/85 bg-card/95 px-3 shadow-[0_10px_30px_rgba(0,0,0,0.16)] dark:shadow-[0_12px_36px_rgba(0,0,0,0.55)] sm:px-4'
              : 'h-12 border-border/75 px-3.5 shadow-[0_8px_28px_rgba(0,0,0,0.10)] dark:shadow-[0_10px_30px_rgba(0,0,0,0.45)] sm:px-5',
          )}
        >
          <div className="flex items-center gap-4 lg:gap-6">
            <Logo compact={scrolled} />
            <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
              <NavItem to="/search">Explore</NavItem>
              {user?.role === 'guest' ? <NavItem to="/bookings">My bookings</NavItem> : null}
              {user?.role === 'guest' ? <NavItem to="/assistant">Assistant</NavItem> : null}
            </nav>
          </div>
          <div className="flex items-center gap-1 sm:gap-1.5">
            <ThemeToggle />
            {status === 'authenticated' ? (
              <>
                <div className="h-4 w-px bg-border/60 mx-0.5 hidden sm:block" />
                <NotificationBell />
                <UserMenu />
              </>
            ) : status === 'anonymous' ? (
              <>
                <div className="h-4 w-px bg-border/60 mx-0.5 hidden sm:block" />
                <Button
                  variant="ghost"
                  size="sm"
                  asChild
                  className="rounded-full px-3.5 sm:px-4 text-sm font-medium hover:bg-muted"
                >
                  <Link to="/signin">Sign in</Link>
                </Button>
                <Button
                  size="sm"
                  asChild
                  className="rounded-full px-4 text-sm font-medium shadow-xs hidden sm:inline-flex"
                >
                  <Link to="/signup">Sign up</Link>
                </Button>
              </>
            ) : null}
          </div>
        </div>
      </header>
      <main id="main" className={cn('flex-1', !isHome && 'pt-16')}>
        {/* Opacity-only fade: a transform here would break position:fixed children. */}
        <motion.div
          key={pathname}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.35, ease: 'easeOut' }}
        >
          <Outlet />
        </motion.div>
      </main>
      <footer className="border-t">
        <div className="text-muted-foreground mx-auto flex w-full max-w-[2200px] flex-col gap-2 px-4 py-8 text-sm sm:flex-row sm:justify-between sm:px-6 lg:px-10 2xl:px-14">
          <span>
            © {new Date().getFullYear()} {BRAND.name} · {BRAND.tagline}
          </span>
          <span className="flex gap-4">
            <Link to="/signup?role=hotel" className="hover:text-foreground">
              List your property
            </Link>
            <Link to="/search" className="hover:text-foreground">
              Explore hotels
            </Link>
          </span>
        </div>
      </footer>
      {user?.role !== 'hotel' && user?.role !== 'admin' ? <ChatWidget /> : null}
    </div>
  )
}
