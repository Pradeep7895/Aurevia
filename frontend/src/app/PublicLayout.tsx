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
          'relative py-1 text-sm font-medium transition-colors duration-150 select-none',
          'after:absolute after:inset-x-0 after:-bottom-1 after:h-px after:origin-left after:bg-current after:transition-transform after:duration-200',
          isActive
            ? 'text-foreground after:h-0.5 after:scale-x-100'
            : 'text-muted-foreground hover:text-foreground after:scale-x-0 hover:after:scale-x-100',
        )
      }
    >
      {children}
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

  useEffect(() => {
    document.title = BRAND.products.stays.pageTitle
  }, [])

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="bg-primary text-primary-foreground fixed -top-full left-4 z-50 rounded-lg px-3 py-2 text-xs font-semibold shadow-md transition-[top] duration-200 focus:top-3"
      >
        Skip to content
      </a>
      <header
        className={cn(
          'bg-background/95 fixed top-0 left-0 z-40 h-16 w-full border-b backdrop-blur transition-colors duration-200',
          scrolled ? 'border-border' : 'border-transparent',
        )}
      >
        <div className="mx-auto flex h-full w-full max-w-[1320px] items-center justify-between gap-4 px-4 sm:px-8 lg:px-12">
          <div className="flex items-center gap-8">
            <Logo />
            <nav className="hidden items-center gap-6 md:flex" aria-label="Main">
              <NavItem to="/search">Find hotels</NavItem>
              {user?.role === 'guest' ? <NavItem to="/bookings">My bookings</NavItem> : null}
              {user?.role === 'guest' ? <NavItem to="/assistant">Assistant</NavItem> : null}
            </nav>
          </div>
          <div className="flex items-center gap-1.5 sm:gap-2">
            <ThemeToggle />
            {status === 'authenticated' ? (
              <>
                <NotificationBell />
                <UserMenu />
              </>
            ) : status === 'anonymous' ? (
              <>
                <Button variant="ghost" size="sm" asChild>
                  <Link to="/signin">Sign in</Link>
                </Button>
                <Button size="sm" asChild className="hidden sm:inline-flex">
                  <Link to="/signup">Create account</Link>
                </Button>
              </>
            ) : null}
          </div>
        </div>
      </header>
      <main id="main" className="flex-1 pt-16">
        {/* Opacity-only fade: a transform here would break position:fixed children. */}
        <motion.div
          key={pathname}
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 0.2, ease: 'easeOut' }}
        >
          <Outlet />
        </motion.div>
      </main>
      <footer className="border-t">
        <div className="text-muted-foreground mx-auto grid w-full max-w-[1320px] gap-6 px-4 py-10 text-sm sm:px-8 md:grid-cols-[1fr_auto] md:items-center lg:px-12">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <Logo />
            <span>© {new Date().getFullYear()}</span>
          </div>
          <nav className="flex flex-wrap gap-x-6 gap-y-2" aria-label="Footer">
            <Link to="/search" className="hover:text-foreground transition-colors">
              Find hotels
            </Link>
            <Link to="/signup?role=hotel" className="hover:text-foreground transition-colors">
              List your property
            </Link>
          </nav>
          <p className="text-xs md:col-span-2">Photographs via Unsplash</p>
        </div>
      </footer>
      {user?.role !== 'hotel' && user?.role !== 'admin' ? <ChatWidget /> : null}
    </div>
  )
}
