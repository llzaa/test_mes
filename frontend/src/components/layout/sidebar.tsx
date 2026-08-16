import { MesLogo } from '@/components/brand/mes-logo'
import { Button } from '@/components/ui/button'
import { logout } from '@/features/auth/api/logout'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import { currentUserQuery } from '@/features/auth/queries/current-user-query'
import type { AuthStatus } from '@/features/auth/types'
import { ProjectSwitcher } from '@/features/projects/components/project-switcher'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useLocation } from '@tanstack/react-router'
import {
  Archive,
  ArrowLeftRight,
  BarChart3,
  BookOpen,
  Boxes,
  Briefcase,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  ExternalLink,
  FileText,
  FolderKanban,
  Gauge,
  Layers,
  LayoutDashboard,
  LogOut,
  type LucideIcon,
  Moon,
  Package,
  PackageCheck,
  Ruler,
  Scissors,
  Shield,
  Sun,
  Truck,
  Users,
  Warehouse,
  Wrench,
} from 'lucide-react'
import { useTheme } from 'next-themes'
import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  exact?: boolean
  badge?: number | undefined
  // Optional hover tooltip shown when the sidebar is expanded. Used for the
  // Звіти group, where each report has a one-line description that used to
  // live on the (now removed) /reports/ index cards.
  description?: string
}

interface NavFolderSpec {
  id: string
  label: string
  icon: LucideIcon
  defaultOpen: boolean
  items: NavItem[]
}

type ProjectNavEntry = { kind: 'item'; item: NavItem } | { kind: 'folder'; folder: NavFolderSpec }

interface SidebarProps {
  activeProjectId?: number
}

export function Sidebar({ activeProjectId }: SidebarProps) {
  const collapsed = useUiStore((s) => s.sidebarCollapsed)
  const toggle = useUiStore((s) => s.toggleSidebar)
  const lastActiveProjectId = useUiStore((s) => s.lastActiveProjectId)
  const setLastActiveProjectId = useUiStore((s) => s.setLastActiveProjectId)
  const location = useLocation()

  const isAdmin = useIsAdmin()

  // Shared with the ProjectSwitcher (same query key → one network round-trip);
  // drives both the «Проєкти» badge and the stored-project existence check.
  const { data: projects = [] } = useQuery(projectsListQuery())
  const activeProjectsCount = projects.filter((p) => p.is_active).length

  // Remember the project whenever we're actually viewing one (URL-derived prop).
  // Guarded so global routes (activeProjectId undefined) never clobber it.
  useEffect(() => {
    if (activeProjectId) setLastActiveProjectId(activeProjectId)
  }, [activeProjectId, setLastActiveProjectId])

  // Effective project for the «Поточний проєкт» context. The URL wins while
  // inside `/projects/$id/...`; on a global route we fall back to the remembered
  // project — but only if it still exists, so a deleted project doesn't leave
  // dead nav links. The switcher already degrades gracefully to its prompt.
  const storedValid =
    lastActiveProjectId != null && projects.some((p) => p.id === lastActiveProjectId)
  const effectiveProjectId: number | undefined =
    activeProjectId ??
    (storedValid && lastActiveProjectId != null ? lastActiveProjectId : undefined)

  // Mockup §Sidebar — DOCUMENTS_NAV (Shell.jsx). Global documents group.
  // Backend `GET /api/work-orders` already supports cross-project listing,
  // so «Наряди» links straight to the global list — no activeProjectId
  // dependency. Same pattern as the 4 ADR-0003 documents below.
  const documentsGroup: NavFolderSpec = {
    id: 'documents',
    label: messages.nav.folderDocuments,
    icon: Archive,
    // All folders are collapsed by default and auto-open when a child route is
    // active (NavFolder) — one consistent policy across Документи / Звіти /
    // Довідники instead of Документи being the odd one out.
    defaultOpen: false,
    items: [
      { to: '/work-orders', label: messages.nav.workOrders, icon: Scissors, exact: false },
      {
        to: '/material-issues',
        label: messages.nav.materialIssues,
        icon: PackageCheck,
        exact: false,
      },
      {
        to: '/production-reports',
        label: messages.nav.productionReports,
        icon: ClipboardList,
        exact: false,
      },
      { to: '/goods-receipts', label: messages.nav.goodsReceipts, icon: Truck, exact: false },
      {
        to: '/stock-receipts',
        label: messages.nav.stockReceipts,
        icon: FileText,
        exact: false,
      },
      {
        to: '/transfers',
        label: messages.nav.transfers,
        icon: Warehouse,
        exact: false,
      },
    ],
  }

  // Звіти — small, finite set (2 real reports today, ceiling 4-5). A dedicated
  // /reports/ index page felt empty, so reports live here as an expandable
  // group mirroring Документи. Each item links straight to the report; the
  // old card descriptions survive as hover tooltips. Closed by default
  // (auto-opens when a report is active), like Довідники.
  const reportsGroup: NavFolderSpec = {
    id: 'reports',
    label: messages.nav.reports,
    icon: BarChart3,
    defaultOpen: false,
    items: [
      {
        to: '/reports/stock-movements/',
        label: messages.reports.views.movements,
        icon: ArrowLeftRight,
        exact: false,
        description: messages.reports.stockMovements.description,
      },
      {
        to: '/reports/deficit/',
        label: messages.reports.deficit.title,
        icon: Gauge,
        exact: false,
        description: messages.reports.deficit.description,
      },
    ],
  }

  const globalNav: ProjectNavEntry[] = [
    {
      kind: 'item',
      item: {
        to: '/projects/',
        label: messages.nav.projects,
        icon: FolderKanban,
        exact: true,
        badge: activeProjectsCount > 0 ? activeProjectsCount : undefined,
      },
    },
    { kind: 'folder', folder: documentsGroup },
    {
      kind: 'item',
      // `Boxes` (physical stock) distinct from Номенклатура's `Layers` (catalog)
      // — the two used to share one icon.
      item: { to: '/stock', label: messages.nav.stock, icon: Boxes, exact: false },
    },
    { kind: 'folder', folder: reportsGroup },
    // Admin-only catalog / references tail. Not in the mockup, but real
    // production needs them and they don't conflict with the global
    // Документи group above.
    ...(isAdmin
      ? [
          {
            kind: 'item' as const,
            item: {
              to: '/nomenclature',
              label: messages.nav.globalNomenclature,
              icon: Layers,
              exact: true,
            },
          },
          {
            kind: 'folder' as const,
            folder: {
              id: 'references',
              label: messages.nav.folderReferences,
              icon: BookOpen,
              defaultOpen: false,
              items: [
                {
                  to: '/references/units',
                  label: messages.nav.refUnits,
                  icon: Ruler,
                  exact: true,
                },
                {
                  to: '/references/operations',
                  label: messages.nav.refOperations,
                  icon: Wrench,
                  exact: true,
                },
                {
                  to: '/references/positions',
                  label: messages.nav.refPositions,
                  icon: Briefcase,
                  exact: true,
                },
                {
                  to: '/references/users',
                  label: messages.nav.refUsers,
                  icon: Users,
                  exact: true,
                },
                {
                  to: '/references/warehouses/',
                  label: messages.nav.refWarehouses,
                  icon: Warehouse,
                  exact: false,
                },
              ],
            },
          },
        ]
      : []),
  ]

  // Mockup §Sidebar — PROJECT_NAV (Shell.jsx) is FLAT, no NavGroups.
  // Дашборд / Структура виробу / Склад / Дефіцити — that's it. WO / Receipts
  // moved to the global Документи group above.
  const projectNav: ProjectNavEntry[] = effectiveProjectId
    ? [
        {
          kind: 'item',
          item: {
            to: `/projects/${effectiveProjectId}`,
            label: messages.nav.dashboard,
            icon: LayoutDashboard,
            exact: true,
          },
        },
        {
          kind: 'item',
          item: {
            to: `/projects/${effectiveProjectId}/nomenclature`,
            label: messages.nav.productStructure,
            icon: Package,
          },
        },
      ]
    : []

  // Normalize trailing slashes on both sides — TanStack Router rewrites
  // `/projects/1` to `/projects/1/`, so a naive `===` between the link's
  // declared `to` and the live `pathname` misfires for every project
  // page. The startsWith branch also guards against `/foo` matching
  // `/foobar` by requiring the boundary slash.
  const isActive = (to: string, exact?: boolean) => {
    const path = location.pathname.replace(/\/+$/, '')
    const target = to.replace(/\/+$/, '')
    if (exact) return path === target
    return path === target || path.startsWith(`${target}/`)
  }

  return (
    <aside
      data-collapsed={collapsed}
      style={{ containerType: 'inline-size' }}
      className={cn(
        'flex flex-col border-r border-border bg-background text-sm transition-all',
        collapsed ? 'w-14' : 'w-[240px]',
      )}
    >
      <div className="border-b border-border px-3 py-3">
        <div className={cn('flex items-center gap-1', collapsed ? 'flex-col' : 'justify-between')}>
          <span className="text-accent">
            <MesLogo variant={collapsed ? 'mark' : 'full'} size={22} />
          </span>
          <Button
            variant="ghost"
            size="icon"
            onClick={toggle}
            className={cn('h-6 w-6 shrink-0', collapsed && 'mt-1')}
            aria-label={collapsed ? 'Розгорнути меню' : 'Згорнути меню'}
          >
            {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
          </Button>
        </div>
        {!collapsed && (
          <div className="mt-1 text-[10px] tracking-[0.02em] text-muted-foreground">
            Система управління виробництвом
          </div>
        )}
      </div>

      <nav className="flex flex-col gap-1 p-2">
        {!collapsed && (
          <div className="mx-2 mt-1 mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            Глобальне
          </div>
        )}
        {globalNav.map((entry) =>
          entry.kind === 'item' ? (
            <NavLink
              key={entry.item.to}
              item={entry.item}
              active={isActive(entry.item.to, entry.item.exact)}
              collapsed={collapsed}
            />
          ) : (
            <NavFolder
              key={entry.folder.id}
              folder={entry.folder}
              isActive={isActive}
              collapsed={collapsed}
            />
          ),
        )}

        {projectNav.length > 0 && (
          <>
            {!collapsed && (
              <>
                <div className="mx-2 mt-3 mb-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  Поточний проєкт
                </div>
                <div className="mx-2 mb-2">
                  <ProjectSwitcher activeProjectId={effectiveProjectId} />
                </div>
              </>
            )}
            {projectNav.map((entry) =>
              entry.kind === 'item' ? (
                <NavLink
                  key={entry.item.to}
                  item={entry.item}
                  active={isActive(entry.item.to, entry.item.exact)}
                  collapsed={collapsed}
                />
              ) : (
                <NavFolder
                  key={entry.folder.id}
                  folder={entry.folder}
                  isActive={isActive}
                  collapsed={collapsed}
                />
              ),
            )}
          </>
        )}
      </nav>

      <SidebarFooter collapsed={collapsed} />
    </aside>
  )
}

/**
 * Sidebar footer (Shell.jsx §5.5a.3 + .5a.4):
 *
 *   ┌────────── theme toggle (full-width row) ──────────┐
 *   ├────────── user block (avatar + name + role) ──────┤
 *   ├────────── logout (red on hover) ──────────────────┤
 *   └────────── admin link (external) ──────────────────┘
 *
 * In collapsed mode every row degrades to an icon-only square sized to
 * the sidebar width (w-10 with the chrome we already have).
 */
function SidebarFooter({ collapsed }: { collapsed: boolean }) {
  return (
    <div className={cn('mt-auto flex flex-col gap-2 p-2 border-t border-border')}>
      <ThemeToggleRow collapsed={collapsed} />
      <UserBlock collapsed={collapsed} />
      <LogoutButton collapsed={collapsed} />
      <AdminLink collapsed={collapsed} />
    </div>
  )
}

function ThemeToggleRow({ collapsed }: { collapsed: boolean }) {
  const { resolvedTheme, setTheme } = useTheme()
  const dark = resolvedTheme === 'dark'
  const Icon = dark ? Sun : Moon
  const label = dark ? messages.sidebar.themeLight : messages.sidebar.themeDark

  const onClick = () => {
    const next = dark ? 'light' : 'dark'
    if (!('startViewTransition' in document)) {
      setTheme(next)
      return
    }
    document.startViewTransition(() => {
      flushSync(() => setTheme(next))
    })
  }

  return (
    <button
      type="button"
      onClick={onClick}
      title={collapsed ? label : undefined}
      aria-label={label}
      className={cn(
        'flex h-9 items-center gap-2.5 rounded-md border border-border bg-secondary text-[11px] text-muted-foreground transition-colors hover:text-foreground',
        collapsed ? 'justify-center px-0' : 'px-2.5',
      )}
    >
      <Icon size={14} className="shrink-0" />
      {!collapsed && <span className="truncate">{label}</span>}
    </button>
  )
}

function UserBlock({ collapsed }: { collapsed: boolean }) {
  const { data } = useQuery(currentUserQuery())
  const status = data as AuthStatus | null
  const user = status?.authenticated ? status.user : null

  if (!user) return null

  const displayName = formatDisplayName(user)
  const role = user.is_staff ? messages.sidebar.roleAdmin : messages.sidebar.roleUser
  const initial = pickInitial(user)

  if (collapsed) {
    return (
      <div className="flex justify-center" title={`${displayName} · ${role}`}>
        <Avatar initial={initial} />
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2.5 rounded-md border border-border bg-secondary p-2">
      <Avatar initial={initial} />
      <div className="min-w-0 flex-1 leading-tight">
        <div className="truncate text-xs font-semibold text-foreground">{displayName}</div>
        <div className="text-[10.5px] text-muted-foreground">{role}</div>
      </div>
    </div>
  )
}

function Avatar({ initial }: { initial: string }) {
  return (
    <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-accent text-[13px] font-bold text-accent-fg">
      {initial}
    </div>
  )
}

function LogoutButton({ collapsed }: { collapsed: boolean }) {
  const queryClient = useQueryClient()
  const [pending, setPending] = useState(false)
  const onClick = async () => {
    if (pending) return
    setPending(true)
    try {
      await logout(queryClient)
    } catch {
      setPending(false)
    }
  }
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={pending}
      title={collapsed ? messages.auth.logout : undefined}
      aria-label={messages.auth.logout}
      className={cn(
        'flex h-9 items-center gap-2.5 rounded-md text-xs text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive disabled:opacity-50',
        collapsed ? 'justify-center px-0' : 'px-2.5',
      )}
    >
      <LogOut size={15} className="shrink-0" />
      {!collapsed && <span className="truncate">{messages.auth.logout}</span>}
    </button>
  )
}

function AdminLink({ collapsed }: { collapsed: boolean }) {
  return (
    <a
      href="/admin/"
      target="_blank"
      rel="noopener noreferrer"
      className={cn(
        'flex h-9 items-center gap-2.5 rounded-md text-xs text-muted-foreground transition-colors hover:bg-secondary/50 hover:text-foreground',
        collapsed ? 'justify-center px-0' : 'px-2.5',
      )}
      title={collapsed ? messages.nav.admin : undefined}
    >
      <Shield size={15} className="shrink-0" />
      {!collapsed && (
        <>
          <span className="truncate">{messages.nav.admin}</span>
          <ExternalLink size={12} className="ml-auto shrink-0 opacity-60" />
        </>
      )}
    </a>
  )
}

/**
 * Expandable group of nav items (Shell.jsx §5.5a — `NavGroup`).
 *
 *  - Local open/closed state. Default from `folder.defaultOpen`.
 *  - Auto-opens when any child becomes active (e.g. after navigation).
 *  - maxHeight animation: collapsed → 0px; opening → measured scrollHeight,
 *    settles to `none` so nested popovers can expand freely.
 *  - When sidebar is collapsed (icon-only), the folder degenerates to a flat
 *    list of icon-only items (no header, no animation) — matches handoff.
 */
function NavFolder({
  folder,
  isActive,
  collapsed,
}: {
  folder: NavFolderSpec
  isActive: (to: string, exact?: boolean) => boolean
  collapsed: boolean
}) {
  const hasActive = folder.items.some((it) => isActive(it.to, it.exact))
  // Open on mount when default-open OR a child is already active (deep-link into
  // an otherwise-closed folder).
  const [open, setOpen] = useState(folder.defaultOpen || hasActive)
  const bodyRef = useRef<HTMLDivElement>(null)
  const [maxH, setMaxH] = useState<string>(folder.defaultOpen || hasActive ? 'none' : '0px')
  const prevHasActive = useRef(hasActive)

  // Auto-open only when a child TRANSITIONS to active (navigation into the
  // folder) — not on every render. Tracking the previous value via a ref
  // (instead of depending on `open`) lets a manual collapse of the *active*
  // folder stick; the old `[hasActive, open]` effect snapped it straight back
  // open, so you could never close the folder containing the current page.
  useEffect(() => {
    if (hasActive && !prevHasActive.current) setOpen(true)
    prevHasActive.current = hasActive
  }, [hasActive])

  // Animate maxHeight between 0 and scrollHeight, then release to `none`.
  useEffect(() => {
    const el = bodyRef.current
    if (!el) return
    if (open) {
      const target = `${el.scrollHeight}px`
      setMaxH(target)
      const t = setTimeout(() => setMaxH('none'), 220)
      return () => clearTimeout(t)
    }
    // closing: snapshot current height, then drop to 0 next frame
    setMaxH(`${el.scrollHeight}px`)
    const raf = requestAnimationFrame(() => setMaxH('0px'))
    return () => cancelAnimationFrame(raf)
  }, [open])

  if (collapsed) {
    return (
      <div className="flex flex-col gap-1">
        {/* Icon-only mode drops the folder header, so a hairline marks where one
            group's icons end and the next begins. Each item keeps its `title`
            tooltip (see NavLink) for identification. */}
        <div className="mx-auto my-1 h-px w-6 bg-border" aria-hidden />
        {folder.items.map((it) => (
          <NavLink key={it.to} item={it} active={isActive(it.to, it.exact)} collapsed={collapsed} />
        ))}
      </div>
    )
  }

  const HeaderIcon = folder.icon
  return (
    <div className="flex flex-col">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className={cn(
          'flex h-9 items-center gap-2.5 rounded px-2.5 transition-colors',
          hasActive
            ? 'text-foreground'
            : 'text-muted-foreground hover:bg-secondary/50 hover:text-foreground',
        )}
      >
        <HeaderIcon size={16} className="shrink-0" />
        <span className="truncate text-[12.5px] font-medium">{folder.label}</span>
        <ChevronDown
          size={14}
          className={cn(
            'ml-auto shrink-0 text-muted-foreground transition-transform duration-200',
            open ? 'rotate-0' : '-rotate-90',
          )}
        />
      </button>
      <div
        ref={bodyRef}
        style={{ maxHeight: maxH }}
        className="overflow-hidden transition-[max-height] duration-200 ease-out"
      >
        <div
          className={cn(
            'ml-5 flex flex-col gap-1 border-l pl-2 py-1',
            hasActive ? 'border-accent/40' : 'border-border',
          )}
        >
          {folder.items.map((it) => (
            <NavLink
              key={it.to}
              item={it}
              active={isActive(it.to, it.exact)}
              collapsed={collapsed}
            />
          ))}
        </div>
      </div>
    </div>
  )
}

function NavLink({
  item,
  active,
  collapsed,
}: {
  item: NavItem
  active: boolean
  collapsed: boolean
}) {
  const Icon = item.icon
  return (
    <Link
      to={item.to}
      className={cn(
        'relative flex h-9 items-center gap-2.5 rounded px-2.5 transition-colors',
        active
          ? // MES Shell.jsx §5.5a.2 — active item: tinted bg + lime accent text +
            // 3px accent bar with glow on the right edge.
            'bg-accent/10 font-medium text-accent after:absolute after:right-0 after:top-1/2 after:h-3.5 after:w-[3px] after:-translate-y-1/2 after:rounded-full after:bg-accent after:shadow-[0_0_6px_rgba(174,234,0,0.6)]'
          : 'text-muted-foreground hover:bg-secondary/50 hover:text-foreground',
      )}
      aria-current={active ? 'page' : undefined}
      title={collapsed ? item.label : item.description}
    >
      <Icon size={16} className="shrink-0" />
      {!collapsed && <span className="truncate">{item.label}</span>}
      {!collapsed && item.badge !== undefined && (
        <span
          className={cn(
            'ml-auto inline-flex min-w-[18px] items-center justify-center rounded-full border px-1.5 py-px text-[10.5px] font-mono tabular-nums',
            active
              ? 'border-accent/35 bg-accent/10 text-accent'
              : 'border-border bg-secondary text-muted-foreground',
          )}
        >
          {item.badge}
        </span>
      )}
    </Link>
  )
}

interface BasicUser {
  email: string
  first_name?: string | null
  last_name?: string | null
}

function formatDisplayName(user: BasicUser): string {
  const first = (user.first_name ?? '').trim()
  const last = (user.last_name ?? '').trim()
  if (first && last) return `${first} ${last[0]}.`
  if (first) return first
  if (last) return last
  return user.email.split('@')[0] ?? user.email
}

function pickInitial(user: BasicUser): string {
  const first = (user.first_name ?? '').trim()
  if (first) return first[0]?.toUpperCase() ?? '?'
  const local = user.email.split('@')[0] ?? ''
  return local[0]?.toUpperCase() ?? '?'
}
