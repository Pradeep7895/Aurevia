import { BRAND } from '@/lib/brand'
import { cn } from '@/lib/utils'

/**
 * Minimal architectural 'A' monogram resembling a symmetrical doorway/entrance
 * in champagne gold (#D8BC83) and antique gold (#BFA36B) on deep midnight teal (#09201D).
 */
export function BrandMonogram({
  className,
  tone = 'dark',
}: {
  className?: string
  tone?: 'dark' | 'light'
}) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={cn('shrink-0', className)}
    >
      <rect
        x="0.75"
        y="0.75"
        width="30.5"
        height="30.5"
        rx="8.5"
        fill={tone === 'light' ? '#173E37' : '#09201D'}
        stroke="#BFA36B"
        strokeOpacity={tone === 'light' ? '0.55' : '0.45'}
        strokeWidth="1.25"
      />
      <path
        d="M16 6L7.5 25.5H10.7L16 12.6L21.3 25.5H24.5L16 6Z"
        fill="#D8BC83"
      />
      <rect x="11.5" y="19.2" width="9" height="2.1" rx="0.6" fill="#BFA36B" />
    </svg>
  )
}

export function BrandLogo({
  variant = 'full',
  compact = false,
  product,
  tone = 'auto',
  className,
}: {
  variant?: 'full' | 'mark'
  compact?: boolean
  product?: string
  tone?: 'auto' | 'dark' | 'light' | 'hero'
  className?: string
}) {
  return (
    <span className={cn('inline-flex items-center gap-2.5 select-none', className)}>
      <BrandMonogram
        tone={tone === 'light' ? 'light' : 'dark'}
        className={cn(
          'transition-[width,height,transform] duration-300 ease-out group-hover:scale-105',
          compact ? 'size-6.5' : 'size-7',
        )}
      />
      {variant === 'full' ? (
        <span className="flex flex-col leading-none">
          <span
            className={cn(
              'font-display font-bold tracking-[0.16em] transition-[font-size,color] duration-300 ease-out',
              tone === 'light'
                ? 'text-[#09201D] group-hover:text-[#173E37]'
                : tone === 'hero'
                  ? 'text-[#F0E8D7] group-hover:text-[#D8BC83]'
                  : 'text-foreground group-hover:text-[#D8BC83]',
              compact ? 'text-[14px]' : 'text-[15px]',
            )}
          >
            {BRAND.name}
          </span>
          {product ? (
            <span className="mt-0.5 text-[10px] font-semibold tracking-[0.18em] uppercase text-[#BFA36B]">
              {product}
            </span>
          ) : null}
        </span>
      ) : null}
    </span>
  )
}
