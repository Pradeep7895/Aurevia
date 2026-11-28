import { motion } from 'framer-motion'
import type { ReactNode } from 'react'

export const EASE_OUT = [0.22, 1, 0.36, 1] as const

/** Fades content up once as it scrolls into view. Respects reduced motion via MotionConfig. */
export function Reveal({
  children,
  delay = 0,
  className,
}: {
  children: ReactNode
  delay?: number
  className?: string
}) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '0px 0px -80px 0px' }}
      transition={{ duration: 0.6, delay, ease: EASE_OUT }}
    >
      {children}
    </motion.div>
  )
}
