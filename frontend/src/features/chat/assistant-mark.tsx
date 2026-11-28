import { cn } from '@/lib/utils'

/** The assistant's mark: a speech bubble holding a four-point spark, gold on midnight teal. */
export function AssistantMark({
  className,
  spin = false,
}: {
  className?: string
  /** Turn the spark a quarter on parent hover (`group`). */
  spin?: boolean
}) {
  return (
    <span
      className={cn(
        'ring-brand-gold/35 inline-flex shrink-0 items-center justify-center rounded-full bg-[#09201D] ring-1',
        className,
      )}
      aria-hidden="true"
    >
      <svg viewBox="0 0 24 24" fill="none" className="size-[58%]">
        <path
          d="M4 11.5A7.5 7.5 0 0 1 11.5 4h1a7.5 7.5 0 0 1 0 15H8.2L4.6 21.4V17A7.46 7.46 0 0 1 4 11.5Z"
          stroke="#D8BC83"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <path
          d="M12 7.6l1.05 2.85 2.85 1.05-2.85 1.05L12 15.4l-1.05-2.85-2.85-1.05 2.85-1.05Z"
          fill="#F0E8D7"
          className={cn(
            'origin-[12px_11.5px] transition-transform duration-500 ease-[cubic-bezier(.2,.8,.2,1)]',
            spin && 'motion-safe:group-hover:rotate-90',
          )}
        />
      </svg>
    </span>
  )
}
