import { MessageSquare, Plus } from 'lucide-react'
import { useEffect } from 'react'

import { Button } from '@/components/ui/button'
import { AssistantMark } from '@/features/chat/assistant-mark'
import { useChat } from '@/features/chat/useChat'
import { ChatView } from '@/features/chat/ChatView'
import { BRAND } from '@/lib/brand'
import { useApiQuery } from '@/lib/hooks'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth'

const ASSISTANT_COPY = {
  hotel: {
    ariaLabel: 'Hotel operations assistant',
    subtitle: 'Live overview of bookings, checked-in guests, room maintenance and housekeeping.',
    inDashboard: true,
  },
  admin: {
    ariaLabel: 'Super Admin platform assistant',
    subtitle: 'Live platform metrics, pending queues, payments, users and security audit logs.',
    inDashboard: true,
  },
  guest: {
    ariaLabel: 'Booking assistant',
    subtitle:
      'Finds hotels, reads reviews, books rooms and manages your bookings. You always confirm payments yourself.',
    inDashboard: false,
  },
} as const

export function AssistantPage() {
  const chat = useChat()
  const user = useAuthStore((s) => s.user)
  const mode = user?.role === 'hotel' || user?.role === 'admin' ? user.role : 'guest'
  const copy = ASSISTANT_COPY[mode]
  useEffect(() => {
    document.title = BRAND.products.intelligence.pageTitle
  }, [])
  const threads = useApiQuery<{ id: string; title: string; last_message_at: string | null }[]>(
    ['chat-threads', chat.threadId, user?.id],
    user ? '/api/v1/chat/threads' : null,
  )

  return (
    <div
      className={cn(
        'mx-auto grid w-full max-w-[1800px] gap-4 md:grid-cols-[260px_1fr]',
        copy.inDashboard
          ? 'h-[calc(100dvh-7.5rem)]'
          : 'h-[calc(100dvh-4rem)] px-4 py-4 sm:px-6 lg:px-10',
      )}
    >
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
        aria-label={copy.ariaLabel}
      >
        <header className="flex items-center justify-between border-b px-4 py-3">
          <div className="flex items-center gap-2.5">
            <AssistantMark className="size-9" />
            <div>
              <p className="font-[family-name:var(--font-display)] text-[17px] leading-tight">
                {BRAND.products.intelligence.name}
              </p>
              <p className="text-muted-foreground text-xs">{copy.subtitle}</p>
            </div>
          </div>
        </header>
        <ChatView chat={chat} />
      </section>
    </div>
  )
}
