import { ref, readonly } from 'vue'

const key = 'vc-theme'
export type Preference = 'system' | 'light' | 'dark'
const media = matchMedia('(prefers-color-scheme: dark)')
function initial(): Preference {
  try {
    const stored = localStorage.getItem(key)
    if (stored === 'light' || stored === 'dark') return stored
  } catch { /* System preference remains usable with storage disabled. */ }
  return 'system'
}
const selected = ref<Preference>(initial())
const resolved = ref<'light' | 'dark'>('light')
function apply() {
  resolved.value = selected.value === 'system' ? (media.matches ? 'dark' : 'light') : selected.value
  document.documentElement.dataset.theme = resolved.value
  const canvas = getComputedStyle(document.documentElement).getPropertyValue('--canvas').trim()
  if (canvas) document.querySelector('meta[name="theme-color"]')?.setAttribute('content', canvas)
}
media.addEventListener('change', apply)
apply()

export const preference = readonly(selected)
export const theme = readonly(resolved)
export function setTheme(value: Preference) {
  selected.value = value
  try { localStorage.setItem(key, value) } catch { /* Applies for this session. */ }
  apply()
}
