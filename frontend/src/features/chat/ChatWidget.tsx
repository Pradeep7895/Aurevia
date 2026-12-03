import { AnimatePresence, motion } from 'framer-motion'
import { Maximize2, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation } from 'react-router'

import { AssistantMark } from '@/features/chat/assistant-mark'
import { ChatView } from '@/features/chat/ChatView'
import { useChat } from '@/features/chat/useChat'
import { BRAND } from '@/lib/brand'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

const EASE = [0.2, 0.8, 0.2, 1] as const

const WIDGET_COPY = {
  hotel: {
    ariaLabel: 'Hotel operations assistant',
    subtitle: 'Bookings, guests, rooms & housekeeping at a glance',
    fullScreenPath: '/hotel/assistant',
  },
  admin: {
    ariaLabel: 'Super Admin platform assistant',
    subtitle: 'Platform metrics, approvals queue, payments & security logs',
    fullScreenPath: '/admin/assistant',
  },
  guest: {
    ariaLabel: 'Booking assistant',
    subtitle: 'Finds, compares and books hotels for you',
    fullScreenPath: '/assistant',
  },
} as const

/** Floating assistant on guest, hotel manager, and Super Admin pages. */
export function ChatWidget() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const role = useAuthStore((s) => s.user?.role)
  const mode = role === 'hotel' || role === 'admin' ? role : 'guest'
  const copy = WIDGET_COPY[mode]
  const chat = useChat()
  if (
    pathname.startsWith('/assistant') ||
    pathname.startsWith('/hotel/assistant') ||
    pathname.startsWith('/admin/assistant') ||
    pathname.startsWith('/checkout')
  ) {
    return null
  }

  const name = BRAND.products.intelligence.name

  return (
    <>
      <AnimatePresence>
        {open && (
          <motion.section
            key="chat-widget"
            aria-label={copy.ariaLabel}
            initial={{ opacity: 0, scale: 0.92, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0, transition: { duration: 0.32, ease: EASE } }}
            exit={{ opacity: 0, scale: 0.95, y: 10, transition: { duration: 0.18, ease: EASE } }}
            className="bg-background fixed inset-x-3 bottom-3 z-50 flex h-[min(660px,calc(100dvh-1.5rem))] origin-bottom-right flex-col overflow-hidden rounded-2xl border shadow-[0_30px_80px_rgba(9,32,29,0.30)] sm:inset-x-auto sm:right-5 sm:bottom-24 sm:h-[min(640px,calc(100dvh-8rem))] sm:w-[400px]"
          >
            <header className="dark:bg-card flex items-center justify-between gap-3 bg-[#09201D] px-4 py-3.5 text-[#F0E8D7] select-none">
              <div className="flex min-w-0 items-center gap-3">
                <AssistantMark className="size-9" />
                <div className="min-w-0">
                  <p className="truncate font-[family-name:var(--font-display)] text-[17px] leading-tight">
                    {name}
                  </p>
                  <p className="truncate text-xs text-[#A6B8AF]">{copy.subtitle}</p>
                </div>
              </div>
              <div className="flex items-center gap-1">
                <Link
                  to={copy.fullScreenPath}
                  title="Open full screen"
                  aria-label="Open full screen"
                  className="inline-flex size-8 items-center justify-center rounded-lg text-[#F0E8D7]/80 transition-colors hover:bg-white/10 hover:text-[#F0E8D7]"
                >
                  <Maximize2 className="size-4" />
                </Link>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  title="Close (conversation kept)"
                  aria-label="Close assistant"
                  className="inline-flex size-8 items-center justify-center rounded-lg text-[#F0E8D7]/80 transition-colors hover:bg-white/10 hover:text-[#F0E8D7] sm:hidden"
                >
                  <X className="size-4" />
                </button>
              </div>
            </header>
            <ChatView chat={chat} compact />
          </motion.section>
        )}
      </AnimatePresence>

      {/* Launcher: stays put and turns into the close control while the panel is open (hidden under the full-width panel on phones). */}
      <div
        className={cn(
          'group fixed right-5 bottom-20 z-50 flex items-center gap-3 lg:bottom-6',
          open && 'max-sm:hidden',
        )}
      >
        {!open ? (
          <span className="bg-card pointer-events-none hidden translate-x-1.5 rounded-full border px-3.5 py-1.5 text-sm font-medium opacity-0 shadow-sm transition-[opacity,transform] duration-200 group-hover:translate-x-0 group-hover:opacity-100 sm:block">
            Ask Aurevia
          </span>
        ) : null}
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-label={open ? 'Close assistant' : `Open ${name}`}
          aria-expanded={open}
          className="focus-visible:ring-brand-gold relative size-14 rounded-full shadow-[0_12px_30px_rgba(9,32,29,0.35)] transition-[transform,box-shadow] duration-200 focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:outline-none active:scale-95 motion-safe:hover:-translate-y-0.5 motion-safe:hover:shadow-[0_16px_36px_rgba(9,32,29,0.42)]"
        >
          <AnimatePresence initial={false} mode="popLayout">
            {open ? (
              <motion.span
                key="close"
                initial={{ rotate: -90, scale: 0.6, opacity: 0 }}
                animate={{ rotate: 0, scale: 1, opacity: 1 }}
                exit={{ rotate: 90, scale: 0.6, opacity: 0 }}
                transition={{ duration: 0.22, ease: EASE }}
                className="ring-brand-gold/35 absolute inset-0 flex items-center justify-center rounded-full bg-[#09201D] text-[#D8BC83] ring-1"
              >
                <X className="size-6" />
              </motion.span>
            ) : (
              <motion.span
                key="mark"
                initial={{ rotate: 90, scale: 0.6, opacity: 0 }}
                animate={{ rotate: 0, scale: 1, opacity: 1 }}
                exit={{ rotate: -90, scale: 0.6, opacity: 0 }}
                transition={{ duration: 0.22, ease: EASE }}
                className="absolute inset-0"
              >
                <AssistantMark className="size-full" spin />
              </motion.span>
            )}
          </AnimatePresence>
        </button>
      </div>
    </>
  )
}
