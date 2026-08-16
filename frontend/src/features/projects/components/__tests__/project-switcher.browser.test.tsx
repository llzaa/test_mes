import { ProjectSwitcher } from '@/features/projects/components/project-switcher'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'

// --- Mock useNavigate to avoid needing a full TanStack Router setup ----------
// ProjectSwitcher calls useNavigate() at render time; without RouterProvider
// (not just RouterContextProvider) this throws. Mock the hook itself.
const mockNavigate = vi.fn()
vi.mock('@tanstack/react-router', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@tanstack/react-router')>()
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  }
})

afterEach(() => {
  mockNavigate.mockReset()
})

function must<T>(value: T | null | undefined, msg: string): T {
  if (value == null) throw new Error(msg)
  return value
}

// --- Fixtures ---------------------------------------------------------------

const PROJECT_A: ProjectSchema = {
  id: 1,
  code: 'A-001',
  name: 'Ворота стальні',
  customer_name: 'Замовник ТОВ',
  notes: '',
  is_active: true,
  created_at: '2026-04-15T09:30:00Z',
}

const PROJECT_B: ProjectSchema = {
  id: 2,
  code: 'B-002',
  name: 'Перекриття',
  customer_name: 'Будівельна компанія',
  notes: '',
  is_active: true,
  created_at: '2026-03-02T08:00:00Z',
}

const PROJECT_C: ProjectSchema = {
  id: 3,
  code: 'C-003',
  name: 'Паркан металевий',
  customer_name: 'Приватна особа',
  notes: '',
  is_active: false,
  created_at: '2025-09-10T12:00:00Z',
}

// --- Helpers ----------------------------------------------------------------

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
    },
  })
}

function renderSwitcher(activeProjectId?: number) {
  const qc = createTestQueryClient()
  // Seed cache so the component's useQuery returns synchronously
  qc.setQueryData(projectsListQuery().queryKey, [PROJECT_A, PROJECT_B, PROJECT_C])

  return render(
    <QueryClientProvider client={qc}>
      <ProjectSwitcher activeProjectId={activeProjectId} />
    </QueryClientProvider>,
  )
}

// --- Tests ------------------------------------------------------------------

test('renders the combobox trigger with accessible label', async () => {
  const screen = renderSwitcher()
  // Base UI Combobox.Trigger renders as a <button> element
  const trigger = screen.container.querySelector('[aria-label="Перемикач проєктів"]')
  expect(trigger).toBeTruthy()
})

test('shows "Виберіть проєкт" placeholder when no active project', async () => {
  const screen = renderSwitcher()
  await expect.element(screen.getByText('Виберіть проєкт')).toBeVisible()
})

test('shows active project code and name when activeProjectId is set', async () => {
  const screen = renderSwitcher(1)
  await expect.element(screen.getByText('A-001')).toBeVisible()
  await expect.element(screen.getByText('Ворота стальні')).toBeVisible()
})

test('shows second active project code when activeProjectId matches PROJECT_B', async () => {
  const screen = renderSwitcher(2)
  await expect.element(screen.getByText('B-002')).toBeVisible()
  await expect.element(screen.getByText('Перекриття')).toBeVisible()
})

test('opens popup on trigger click and shows project options', async () => {
  const screen = renderSwitcher()
  const trigger = must(
    screen.container.querySelector<HTMLElement>('[aria-label="Перемикач проєктів"]'),
    'trigger not found',
  )
  await userEvent.click(trigger)

  await vi.waitFor(() => {
    // Combobox.Portal renders to document.body — query items from the document
    const options = document.querySelectorAll('[role="option"]')
    expect(options.length).toBeGreaterThan(0)
  })
})

test('typing in the combobox input filters the options list', async () => {
  const screen = renderSwitcher()
  const trigger = must(
    screen.container.querySelector<HTMLElement>('[aria-label="Перемикач проєктів"]'),
    'trigger not found',
  )
  await userEvent.click(trigger)

  // Wait for popup to open
  await vi.waitFor(() => {
    expect(document.querySelector('input[placeholder="Пошук проєкту…"]')).toBeTruthy()
  })

  const input = must(
    document.querySelector<HTMLInputElement>('input[placeholder="Пошук проєкту…"]'),
    'search input not found',
  )
  await userEvent.type(input, 'Паркан')

  await vi.waitFor(() => {
    const options = document.querySelectorAll('[role="option"]')
    expect(options.length).toBe(1)
    expect(options[0]?.textContent).toContain('C-003')
  })
})

test('"Нічого не знайдено" appears when search matches nothing', async () => {
  const screen = renderSwitcher()
  const trigger = must(
    screen.container.querySelector<HTMLElement>('[aria-label="Перемикач проєктів"]'),
    'trigger not found',
  )
  await userEvent.click(trigger)

  await vi.waitFor(() => {
    expect(document.querySelector('input[placeholder="Пошук проєкту…"]')).toBeTruthy()
  })

  const input = must(
    document.querySelector<HTMLInputElement>('input[placeholder="Пошук проєкту…"]'),
    'search input not found',
  )
  await userEvent.type(input, 'XXXXNONEXISTENT')

  await vi.waitFor(() => {
    const allText = document.body.textContent ?? ''
    expect(allText).toContain('Нічого не знайдено')
  })
})

test('clicking a project option calls navigate with the project id', async () => {
  const screen = renderSwitcher()
  const trigger = must(
    screen.container.querySelector<HTMLElement>('[aria-label="Перемикач проєктів"]'),
    'trigger not found',
  )
  await userEvent.click(trigger)

  await vi.waitFor(() => {
    const options = document.querySelectorAll('[role="option"]')
    expect(options.length).toBeGreaterThan(0)
  })

  // Click the first option (PROJECT_A)
  const firstOption = must(
    document.querySelector<HTMLElement>('[role="option"]'),
    'first option not found',
  )
  await userEvent.click(firstOption)

  await vi.waitFor(() => {
    expect(mockNavigate).toHaveBeenCalledWith({
      to: '/projects/$projectId/',
      params: { projectId: 1 },
    })
  })
})
