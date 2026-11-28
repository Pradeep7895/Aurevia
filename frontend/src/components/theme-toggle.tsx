import { Monitor, Moon, Sun } from 'lucide-react'
import { useEffect } from 'react'

import { Button } from '@/components/ui/button'
import { applyTheme, useThemeStore, type ThemePreference } from '@/stores/theme'

const NEXT: Record<ThemePreference, ThemePreference> = {
  light: 'dark',
  dark: 'system',
  system: 'light',
}
const LABEL: Record<ThemePreference, string> = {
  light: 'Light theme',
  dark: 'Dark theme',
  system: 'System theme',
}

export function ThemeToggle() {
  const { preference, setPreference } = useThemeStore()

  // Follow OS changes while on "system".
  useEffect(() => {
    if (preference !== 'system') return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => applyTheme('system')
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [preference])

  const Icon = preference === 'light' ? Sun : preference === 'dark' ? Moon : Monitor
  return (
    <Button
      variant="ghost"
      size="icon"
      className="size-8 rounded-full"
      aria-label={`${LABEL[preference]} (click to change)`}
      title={LABEL[preference]}
      onClick={() => setPreference(NEXT[preference])}
    >
      <Icon />
    </Button>
  )
}
