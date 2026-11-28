import { AnimatePresence, motion } from 'framer-motion'
import { Maximize2, Minus, Sparkles, X } from 'lucide-react'
import { useState } from 'react'
import { Link, useLocation } from 'react-router'

import { BrandMonogram } from '@/components/brand-logo'
import { Button } from '@/components/ui/button'
import { useChat } from '@/features/chat/useChat'
import { ChatView } from '@/features/chat/ChatView'
import { BRAND } from '@/lib/brand'

/** Floating assistant available on every guest page with smooth slide-in / fade animations. */
export function ChatWidget() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const chat = useChat()
  if (pathname.startsWith('/assistant') || pathname.startsWith('/checkout')) return null

  return (
    <>
      <AnimatePresence>
        {open && (
          <motion.section
            key="chat-widget"
            aria-label="Booking assistant"
            initial={{ opacity: 0, y: 35, scale: 0.94 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 28, scale: 0.95 }}
            transition={{
              duration: 0.45,
              ease: [0.16, 1, 0.3, 1],
            }}
            className="fixed inset-x-3 bottom-3 sm:inset-x-auto sm:right-4 sm:bottom-4 z-50 flex h-[min(650px,calc(100dvh-1.5rem))] w-auto sm:w-[420px] origin-bottom-right flex-col overflow-hidden rounded-2xl border border-border/70 bg-background shadow-2xl backdrop-blur-sm"
          >
            {/* Header */}
            <header className="bg-primary text-primary-foreground flex items-center justify-between px-4 py-3 shadow-sm select-none">
              <div className="flex items-center gap-2.5">
                <div className="relative flex items-center justify-center">
                  <BrandMonogram className="size-8" />
                  <span className="absolute -top-0.5 -right-0.5 flex size-2.5">
                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex size-2.5 rounded-full bg-emerald-400 border border-primary" />
                  </span>
                </div>
                <div>
                  <div className="flex items-center gap-1.5 text-sm font-semibold tracking-tight font-display">
                    <span>{BRAND.products.intelligence.name}</span>
                    <Sparkles className="size-3 text-brand-gold opacity-95" />
                  </div>
                  <div className="text-[11px] opacity-85 leading-none">
                    Search, compare &amp; book stays
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-0.5">
                <Button
                  variant="ghost"
                  size="icon"
                  className="text-primary-foreground size-8 rounded-lg hover:bg-white/15 transition-colors"
                  onClick={() => setOpen(false)}
                  title="Minimize assistant (conversation kept)"
                  aria-label="Minimize assistant"
                >
                  <Minus className="size-4" />
                </Button>
                <Button
                  asChild
                  variant="ghost"
                  size="icon"
                  className="text-primary-foreground size-8 rounded-lg hover:bg-white/15 transition-colors"
                  title="Open full screen"
                  aria-label="Open full screen"
                >
                  <Link to="/assistant">
                    <Maximize2 className="size-4" />
                  </Link>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  className="text-primary-foreground size-8 rounded-lg hover:bg-white/15 transition-colors"
                  onClick={() => setOpen(false)}
                  title="Close assistant"
                  aria-label="Close assistant"
                >
                  <X className="size-4" />
                </Button>
              </div>
            </header>

            {/* Chat Body */}
            <ChatView chat={chat} compact />
          </motion.section>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {!open && (
          <motion.div
            initial={{ opacity: 0, scale: 0.85, y: 15 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.85, y: 15 }}
            transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
            className="fixed right-4 bottom-20 z-40 lg:bottom-6"
          >
            <Button
              onClick={() => setOpen(true)}
              className="group relative h-12 rounded-full px-5 shadow-xl transition-all duration-300 hover:shadow-2xl hover:scale-105 active:scale-95 flex items-center gap-2.5 font-medium"
              aria-label={`Open ${BRAND.products.intelligence.name}`}
            >
              <div className="relative flex size-5 items-center justify-center">
                <Sparkles className="size-4 text-brand-gold transition-transform duration-300 group-hover:rotate-12" />
                <span className="absolute -top-1 -right-1 flex size-2">
                  <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                  <span className="relative inline-flex size-2 rounded-full bg-emerald-400" />
                </span>
              </div>
              <span>{BRAND.products.intelligence.name}</span>
            </Button>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}
