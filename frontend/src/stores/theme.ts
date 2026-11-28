import { create } from 'zustand'

export type ThemePreference = 'light' | 'dark'
const STORAGE_KEY = 'hms-theme'

// A saved choice wins; first visit (or an old "system" value) follows the OS once, then sticks.
function readPreference(): ThemePreference {
  try {
    const v = localStorage.getItem(STORAGE_KEY)
    if (v === 'light' || v === 'dark') return v
  } catch {
    /* storage unavailable (private mode) */
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function applyTheme(pref: ThemePreference) {
  document.documentElement.classList.toggle('dark', pref === 'dark')
}

interface ThemeState {
  preference: ThemePreference
  setPreference: (pref: ThemePreference) => void
}

export const useThemeStore = create<ThemeState>((set) => ({
  preference: readPreference(),
  setPreference: (preference) => {
    try {
      localStorage.setItem(STORAGE_KEY, preference)
    } catch {
      /* ignore */
    }
    applyTheme(preference)
    set({ preference })
  },
}))
