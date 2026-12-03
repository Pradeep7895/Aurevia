import { motion } from 'framer-motion'
import {
  ArrowUpRight,
  BarChart3,
  BedDouble,
  Building2,
  Calendar,
  Compass,
  CreditCard,
  Loader2,
  LocateFixed,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  Users,
  Wrench,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { AssistantMark } from '@/features/chat/assistant-mark'
import { ChatCard } from '@/features/chat/ChatCards'
import type { useChat } from '@/features/chat/useChat'
import { BRAND } from '@/lib/brand'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'
import { useLocationStore } from '@/stores/location'

const GUEST_SUGGESTIONS = [
  { icon: LocateFixed, text: 'Hotels near me for tonight' },
  { icon: Compass, text: 'Best family hotel in Goa this weekend' },
  { icon: Sparkles, text: 'Couple-friendly stay in Jaipur under ₹5,000 with breakfast' },
  { icon: Calendar, text: 'Show my upcoming bookings' },
]

const MANAGER_SUGGESTIONS = [
  { icon: Calendar, text: "Today's front-desk summary & arrivals" },
  { icon: Users, text: 'Show recent bookings and guest details' },
  { icon: BedDouble, text: 'Who is currently checked in?' },
  { icon: Wrench, text: 'Which rooms are dirty or under maintenance?' },
  { icon: BarChart3, text: "Show unassigned arrivals and tonight's occupancy" },
]

const ADMIN_SUGGESTIONS = [
  { icon: BarChart3, text: 'Platform overview & GMV for the last 30 days' },
  { icon: Building2, text: 'Show pending hotels, cancel requests & reported reviews' },
  { icon: ShieldAlert, text: 'Check recent security & Super Admin audit logs' },
  { icon: CreditCard, text: 'Show failed payments and recent refunds' },
  { icon: Users, text: 'Show top hotels and payouts report this month' },
]

const VIEW_ROLE_CONFIG = {
  hotel: {
    suggestions: MANAGER_SUGGESTIONS,
    greetingSuffix: "how's the front desk today?",
    intro:
      "Ask about today's bookings, checked-in guests, room maintenance, housekeeping status or recent performance.",
    placeholder: "Ask about today's bookings, guests, rooms or housekeeping…",
    allowLocation: false,
  },
  admin: {
    suggestions: ADMIN_SUGGESTIONS,
    greetingSuffix: "here's the platform pulse.",
    intro:
      'Ask about GMV, pending hotel approvals, cancel requests, reported reviews, payments, users or security audit logs.',
    placeholder: 'Ask about GMV, pending hotels, payments, users or audit logs…',
    allowLocation: false,
  },
  guest: {
    suggestions: GUEST_SUGGESTIONS,
    greetingSuffix: 'where are you headed?',
    intro:
      'Ask for a city, a budget or a date. I can compare floors and meal plans, read reviews and book a room for you.',
    placeholder: 'Ask about hotels, dates or your bookings…',
    allowLocation: true,
  },
} as const

/** Very small markdown: **bold** and line breaks. */
function Rich({ text }: { text: string }) {
  return (
    <>
      {text.split('\n').map((line, i) => (
        <p key={i} className="min-h-[1em]">
          {line
            .split(/(\*\*[^*]+\*\*)/g)
            .map((part, j) =>
              part.startsWith('**') && part.endsWith('**') ? (
                <strong key={j}>{part.slice(2, -2)}</strong>
              ) : (
                <span key={j}>{part}</span>
              ),
            )}
        </p>
      ))}
    </>
  )
}

export function ChatView({
  chat,
  compact = false,
}: {
  chat: ReturnType<typeof useChat>
  compact?: boolean
}) {
  const [text, setText] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const user = useAuthStore((s) => s.user)
  const mode = user?.role === 'hotel' || user?.role === 'admin' ? user.role : 'guest'
  const cfg = VIEW_ROLE_CONFIG[mode]
  const suggestions = cfg.suggestions
  const { coords, request } = useLocationStore()

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [chat.items, chat.status, chat.streaming])

  const submit = (value: string) => {
    const v = value.trim()
    if (!v || chat.streaming) return
    setText('')
    void chat.send(v)
  }

  if (chat.available === false) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center text-sm">
        <AssistantMark className="size-12 opacity-80" />
        <div>
          <p className="text-foreground font-semibold">
            {BRAND.products.intelligence.name} is offline
          </p>
          <p className="text-muted-foreground mt-1 max-w-xs text-xs">
            Set GROQ_API_KEY and GROQ_MODEL on the server to enable AI capabilities.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-x-hidden">
      <div
        className="min-h-0 flex-1 space-y-4 overflow-x-hidden overflow-y-auto p-4"
        aria-live="polite"
      >
        {chat.items.length === 0 ? (
          <div className="grid gap-6 pt-2 pb-1">
            <div>
              <AssistantMark className="size-11" />
              <h3 className="mt-4 font-[family-name:var(--font-display)] text-2xl leading-tight font-normal tracking-tight">
                Hi{user ? ` ${user.full_name.split(' ')[0]}` : ''}, {cfg.greetingSuffix}
              </h3>
              <p className="text-muted-foreground mt-1.5 text-sm leading-relaxed">{cfg.intro}</p>
            </div>
            <ul className="grid gap-2">
              {suggestions.map(({ icon: Icon, text }) => (
                <li key={text}>
                  <button
                    type="button"
                    onClick={() => submit(text)}
                    className="group bg-card hover:border-foreground/25 flex w-full items-center gap-3 rounded-xl border px-3 py-2.5 text-left text-sm transition-[border-color,transform] duration-150 motion-safe:hover:-translate-y-px"
                  >
                    <span className="bg-secondary text-primary dark:text-brand-gold flex size-8 shrink-0 items-center justify-center rounded-lg">
                      <Icon className="size-4" />
                    </span>
                    <span className="min-w-0 flex-1 leading-snug">{text}</span>
                    <ArrowUpRight className="text-muted-foreground group-hover:text-foreground size-4 shrink-0 transition-[transform,color] duration-150 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {/* Message Thread */}
        <div className="grid gap-3.5">
          {chat.items.map((item, i) =>
            item.role === 'card' ? (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, ease: 'easeOut' }}
                className={cn(compact ? '' : 'max-w-xl')}
              >
                <ChatCard
                  card={item.card}
                  interrupt={chat.interrupt}
                  onResume={(r) => void chat.resume(r)}
                />
              </motion.div>
            ) : item.role === 'user' ? (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 8, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.25, ease: 'easeOut' }}
                className="flex justify-end"
              >
                <div className="bg-primary text-primary-foreground max-w-[85%] rounded-2xl rounded-tr-xs px-4 py-2.5 text-sm leading-relaxed shadow-2xs">
                  <Rich text={item.content} />
                </div>
              </motion.div>
            ) : (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 8, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.25, ease: 'easeOut' }}
                className="flex max-w-[92%] items-start gap-2.5"
              >
                <AssistantMark className="mt-0.5 size-7" />
                <div className="bg-muted/70 dark:bg-muted/50 border-border/40 text-foreground rounded-2xl rounded-tl-xs border px-4 py-2.5 text-sm leading-relaxed shadow-2xs">
                  <Rich text={item.content} />
                </div>
              </motion.div>
            ),
          )}

          {/* Typing Indicator */}
          {chat.streaming ? (
            <motion.div
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              className="flex items-start gap-2.5"
            >
              <AssistantMark className="mt-0.5 size-7" />
              <div className="bg-muted/70 dark:bg-muted/50 border-border/40 flex items-center gap-1.5 rounded-2xl rounded-tl-xs border px-4 py-3 shadow-2xs">
                <span className="bg-brand-gold size-2 animate-bounce rounded-full [animation-delay:-0.3s]" />
                <span className="bg-brand-gold size-2 animate-bounce rounded-full [animation-delay:-0.15s]" />
                <span className="bg-brand-gold size-2 animate-bounce rounded-full" />
              </div>
              {chat.status ? (
                <span className="text-muted-foreground animate-pulse self-center text-xs">
                  {chat.status}
                </span>
              ) : null}
            </motion.div>
          ) : null}

          {chat.error ? (
            <div
              className="border-destructive/30 bg-destructive/10 text-destructive rounded-xl border px-3 py-2 text-sm"
              role="alert"
            >
              {chat.error}
            </div>
          ) : null}
          <div ref={endRef} />
        </div>
      </div>

      {/* Input Area */}
      <div className="bg-background/80 border-t p-3 backdrop-blur-md">
        {!user ? (
          <p className="text-muted-foreground mb-2 flex items-center gap-1.5 px-1 text-xs">
            <span className="size-1.5 rounded-full bg-amber-500" />
            <span>
              <Link to="/signin" className="text-primary font-semibold hover:underline">
                Sign in
              </Link>{' '}
              to confirm bookings and keep your chats.
            </span>
          </p>
        ) : null}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit(text)
          }}
          className="border-border/70 bg-muted/30 focus-within:bg-background focus-within:border-primary/50 focus-within:ring-primary/20 relative flex items-center rounded-2xl border p-1 transition-all focus-within:ring-2"
        >
          <Textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                submit(text)
              }
            }}
            placeholder={cfg.placeholder}
            rows={1}
            maxLength={2000}
            className="max-h-32 min-h-[42px] resize-none border-0 bg-transparent px-3 py-2.5 text-sm shadow-none focus-visible:ring-0"
            aria-label="Message the assistant"
          />
          <Button
            type="submit"
            size="icon"
            className="size-9 shrink-0 rounded-xl transition-transform active:scale-95"
            disabled={!text.trim() || chat.streaming}
            aria-label="Send message"
          >
            {chat.streaming ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Send className="size-4" />
            )}
          </Button>
        </form>
        <div className="mt-2.5 flex min-w-0 flex-wrap items-center justify-between gap-1.5 px-1 text-xs">
          {cfg.allowLocation ? (
            <button
              type="button"
              onClick={() => void request()}
              className={cn(
                'flex items-center gap-1.5 transition-colors',
                coords ? 'text-primary font-medium' : 'text-muted-foreground hover:text-foreground',
              )}
            >
              <LocateFixed className="size-3.5" />{' '}
              {coords ? 'Using your location' : 'Share location for “near me”'}
            </button>
          ) : (
            <span className="text-muted-foreground truncate">
              {mode === 'admin' ? 'Platform Control' : (user?.hotel?.name ?? 'Hotel Operations')}
            </span>
          )}
          {chat.items.length ? (
            <button
              type="button"
              onClick={chat.reset}
              className="text-muted-foreground hover:text-foreground flex items-center gap-1.5 transition-colors"
            >
              <RotateCcw className="size-3.5" /> New chat
            </button>
          ) : null}
        </div>
      </div>
    </div>
  )
}
