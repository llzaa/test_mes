import { Button } from '@/components/ui/button'
import { Moon, Sun } from 'lucide-react'
import { useTheme } from 'next-themes'
import { flushSync } from 'react-dom'

export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme()

  const toggle = () => {
    const next = resolvedTheme === 'dark' ? 'light' : 'dark'
    if (!('startViewTransition' in document)) {
      setTheme(next)
      return
    }
    document.startViewTransition(() => {
      flushSync(() => setTheme(next))
    })
  }

  // Show the icon of the *current* theme so the button reads as "you are
  // currently in dark mode" / "in light mode". next-themes uses
  // `attribute="data-theme"` (not Tailwind's default `.dark` class), so we
  // can't rely on `dark:` modifiers — use the resolved value directly.
  const Icon = resolvedTheme === 'dark' ? Moon : Sun

  return (
    <Button variant="ghost" size="icon" onClick={toggle} aria-label="Перемкнути тему">
      <Icon size={16} />
    </Button>
  )
}
