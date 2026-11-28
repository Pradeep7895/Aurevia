import { motion } from 'framer-motion'
import {
  Calendar,
  Compass,
  Loader2,
  LocateFixed,
  RotateCcw,
  Send,
  Sparkles,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'

import { BrandMonogram } from '@/components/brand-logo'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ChatCard } from '@/features/chat/ChatCards'
import type { useChat } from '@/features/chat/useChat'
import { BRAND } from '@/lib/brand'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'
import { useLocationStore } from '@/stores/location'

const SUGGESTIONS = [
  { icon: LocateFixed, text: 'Hotels near me for tonight', label: 'Near Me' },
  { icon: Compass, text: 'Best family hotel in Goa this weekend', label: 'Goa Weekend' },
  {
    icon: Sparkles,
    text: 'Couple-friendly stay in Jaipur under ₹5,000 with breakfast',
    label: 'Jaipur Deal',
  },
  { icon: Calendar, text: 'Show my upcoming bookings', label: 'My Bookings' },
]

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
  const { coords, request } = useLocationStore()

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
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
        <BrandMonogram className="size-12 opacity-80" />
        <div>
          <p className="font-semibold text-foreground">
            {BRAND.products.intelligence.name} is offline
          </p>
          <p className="mt-1 text-xs text-muted-foreground max-w-xs">
            Set GROQ_API_KEY and GROQ_MODEL on the server to enable AI capabilities.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-x-hidden">
      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden p-4 space-y-4" aria-live="polite">
        {chat.items.length === 0 ? (
          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.35, ease: 'easeOut' }}
            className="grid gap-4 py-2 min-w-0 w-full"
          >
            {/* Greeting Card */}
            <div className="flex flex-col items-center text-center p-4 rounded-2xl bg-gradient-to-b from-primary/8 via-muted/40 to-transparent border border-border/50 shadow-2xs min-w-0 w-full">
              <div className="relative flex size-12 items-center justify-center mb-3">
                <BrandMonogram className="size-12" />
                <Sparkles className="absolute -top-1.5 -right-1.5 size-4 text-brand-gold fill-brand-gold/60" />
              </div>
              <p className="text-[10px] font-semibold tracking-[0.16em] uppercase text-brand-gold-muted dark:text-brand-gold mb-1">
                {BRAND.products.intelligence.name}
              </p>
              <h3 className="font-bold text-base tracking-tight">
                Hi{user ? ` ${user.full_name.split(' ')[0]}` : ''}! How can I help?
              </h3>
              <p className="mt-1 text-xs text-muted-foreground max-w-xs leading-relaxed">
                Discover exceptional stays — compare floor bands, check verified reviews, and manage your bookings.
              </p>
            </div>

            {/* Suggestions */}
            <div className="space-y-2 min-w-0 w-full">
              <p className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider px-1">
                Suggested prompts
              </p>
              <div className="grid gap-2 min-w-0 w-full">
                {SUGGESTIONS.map((s, idx) => {
                  const Icon = s.icon

                  if (compact) {
                    return (
                      <motion.button
                        key={s.text}
                        type="button"
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                        transition={{ duration: 0.25, delay: idx * 0.05 }}
                        onClick={() => submit(s.text)}
                        className="group flex items-start gap-2.5 w-full min-w-0 max-w-full rounded-xl border border-border/60 bg-card hover:bg-muted hover:border-primary/40 p-2 text-left transition-all shadow-2xs hover:shadow-xs active:scale-[0.99]"
                      >
                        <div className="size-6 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0 mt-0.5 group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                          <Icon className="size-3" />
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="text-[12px] font-medium text-foreground/90 group-hover:text-foreground leading-snug whitespace-normal break-words">
                            {s.text}
                          </p>
                        </div>
                      </motion.button>
                    )
                  }

                  return (
                    <motion.button
                      key={s.text}
                      type="button"
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.25, delay: idx * 0.05 }}
                      onClick={() => submit(s.text)}
                      className="group flex items-center justify-between gap-3 w-full rounded-xl border border-border/60 bg-card hover:bg-muted hover:border-primary/40 p-2.5 text-left text-xs font-medium transition-all shadow-2xs hover:shadow-xs active:scale-[0.99]"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="size-7 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0 group-hover:bg-primary group-hover:text-primary-foreground transition-colors">
                          <Icon className="size-3.5" />
                        </div>
                        <span className="truncate text-foreground/90 group-hover:text-foreground">
                          {s.text}
                        </span>
                      </div>
                      <span className="text-[10px] text-muted-foreground bg-muted/80 px-2 py-0.5 rounded-full shrink-0">
                        {s.label}
                      </span>
                    </motion.button>
                  )
                })}
              </div>
            </div>
          </motion.div>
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
                <div className="max-w-[85%] rounded-2xl rounded-tr-xs bg-primary text-primary-foreground px-4 py-2.5 text-sm shadow-2xs leading-relaxed">
                  <Rich text={item.content} />
                </div>
              </motion.div>
            ) : (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 8, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ duration: 0.25, ease: 'easeOut' }}
                className="flex items-start gap-2.5 max-w-[92%]"
              >
                <BrandMonogram className="size-7 mt-0.5" />
                <div className="bg-muted/70 dark:bg-muted/50 border border-border/40 text-foreground rounded-2xl rounded-tl-xs px-4 py-2.5 text-sm shadow-2xs leading-relaxed">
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
              <BrandMonogram className="size-7 mt-0.5" />
              <div className="bg-muted/70 dark:bg-muted/50 border border-border/40 rounded-2xl rounded-tl-xs px-4 py-3 flex items-center gap-1.5 shadow-2xs">
                <span className="size-2 rounded-full bg-brand-gold animate-bounce [animation-delay:-0.3s]" />
                <span className="size-2 rounded-full bg-brand-gold animate-bounce [animation-delay:-0.15s]" />
                <span className="size-2 rounded-full bg-brand-gold animate-bounce" />
              </div>
              {chat.status ? (
                <span className="text-xs text-muted-foreground self-center animate-pulse">
                  {chat.status}
                </span>
              ) : null}
            </motion.div>
          ) : null}

          {chat.error ? (
            <div className="rounded-xl border border-destructive/30 bg-destructive/10 px-3 py-2 text-destructive text-sm" role="alert">
              {chat.error}
            </div>
          ) : null}
          <div ref={endRef} />
        </div>
      </div>

      {/* Input Area */}
      <div className="border-t bg-background/80 backdrop-blur-md p-3">
        {!user ? (
          <p className="text-muted-foreground mb-2 text-xs flex items-center gap-1.5 px-1">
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
          className="relative flex items-center rounded-2xl border border-border/70 bg-muted/30 focus-within:bg-background focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/20 transition-all p-1"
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
            placeholder="Ask anything about hotels, locations, amenities…"
            rows={1}
            maxLength={2000}
            className="min-h-[42px] max-h-32 resize-none border-0 bg-transparent py-2.5 px-3 text-sm focus-visible:ring-0 shadow-none"
            aria-label="Message the assistant"
          />
          <Button
            type="submit"
            size="icon"
            className="size-9 rounded-xl shrink-0 transition-transform active:scale-95"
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
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-1.5 text-xs px-1 min-w-0">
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
