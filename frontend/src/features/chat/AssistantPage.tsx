import { MessageSquare, Plus, Sparkles } from 'lucide-react'
import { useEffect } from 'react'

import { BrandMonogram } from '@/components/brand-logo'
import { Button } from '@/components/ui/button'
import { useChat } from '@/features/chat/useChat'
import { ChatView } from '@/features/chat/ChatView'
import { BRAND } from '@/lib/brand'
import { useApiQuery } from '@/lib/hooks'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

export function AssistantPage() {
  const chat = useChat()
  const user = useAuthStore((s) => s.user)
  useEffect(() => {
    document.title = BRAND.products.intelligence.pageTitle
  }, [])
  const threads = useApiQuery<{ id: string; title: string; last_message_at: string | null }[]>(
    ['chat-threads', chat.threadId],
    user ? '/api/v1/chat/threads' : null,
  )

  return (
    <div className="mx-auto grid h-[calc(100dvh-4rem)] w-full max-w-[1800px] gap-4 px-4 py-4 sm:px-6 lg:px-10 md:grid-cols-[260px_1fr]">
      <aside className="hidden flex-col gap-2 md:flex">
        <Button onClick={chat.reset} variant="outline" className="justify-start gap-2">
          <Plus className="size-4" /> New chat
        </Button>
        <nav aria-label="Previous chats" className="grid gap-1 overflow-y-auto">
          {threads.data?.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => chat.open(t.id)}
              className={cn(
                'flex items-center gap-2 truncate rounded-lg px-3 py-2 text-left text-sm transition-colors',
                chat.threadId === t.id
                  ? 'bg-primary/10 text-primary font-semibold'
                  : 'hover:bg-muted text-muted-foreground hover:text-foreground',
              )}
            >
              <MessageSquare className="size-4 shrink-0" />{' '}
              <span className="truncate">{t.title}</span>
            </button>
          ))}
          {!user ? (
            <p className="text-muted-foreground px-2 text-xs">Sign in to keep your chats.</p>
          ) : null}
        </nav>
      </aside>
      <section
        className="bg-card flex min-h-0 flex-col overflow-hidden rounded-2xl border shadow-sm"
        aria-label="Booking assistant"
      >
        <header className="border-b px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <BrandMonogram className="size-8" />
            <div>
              <div className="flex items-center gap-1.5 text-sm font-semibold tracking-tight font-display">
                <span>{BRAND.products.intelligence.name}</span>
                <Sparkles className="size-3 text-brand-gold fill-brand-gold/60" />
              </div>
              <p className="text-muted-foreground text-xs">
                Finds hotels, reads reviews, books rooms and manages your bookings. You always confirm payments yourself.
              </p>
            </div>
          </div>
        </header>
        <ChatView chat={chat} />
      </section>
    </div>
  )
}
