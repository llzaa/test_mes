import { InlineCell } from '@/features/work-orders/components/inline-cell'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'

afterEach(() => {
  vi.clearAllMocks()
})

// --- Helpers ---------------------------------------------------------------

const formatNum = (n: number) => String(n)

const parseNum = (raw: string): number | null => {
  const trimmed = raw.trim()
  if (trimmed === '') return null
  const n = Number(trimmed)
  return Number.isFinite(n) ? n : null
}

// --- Tests ----------------------------------------------------------------

test('renders the formatted value as the input value', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={42}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await expect.element(input).toHaveValue('42')
  expect(onSave).not.toHaveBeenCalled()
})

test('edit + blur calls onSave with the parsed value', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={10}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await userEvent.click(input)
  await userEvent.fill(input, '25')
  // Blur the input by clicking the document body
  await userEvent.click(screen.container.ownerDocument.body)

  await vi.waitFor(() => {
    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onSave).toHaveBeenCalledWith(25)
  })
})

test('invalid input on blur does NOT call onSave and reverts the draft text', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={10}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await userEvent.click(input)
  await userEvent.fill(input, 'not-a-number')
  await userEvent.click(screen.container.ownerDocument.body)

  // Hold for a tick to ensure no save happens.
  await new Promise<void>((r) => setTimeout(r, 50))
  expect(onSave).not.toHaveBeenCalled()
  await expect.element(input).toHaveValue('10')
})

test('disabled input blocks editing and never calls onSave', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={10}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      disabled
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await expect.element(input).toBeDisabled()
  // Click on body to ensure any pending blur cycle is irrelevant; even if
  // the test environment lets us focus a disabled input, commit() short-circuits.
  await userEvent.click(screen.container.ownerDocument.body)
  expect(onSave).not.toHaveBeenCalled()
})

test('Enter key triggers blur which commits the edit', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={5}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await userEvent.click(input)
  await userEvent.fill(input, '99')
  await userEvent.keyboard('{Enter}')

  await vi.waitFor(() => {
    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onSave).toHaveBeenCalledWith(99)
  })
})

test('Escape key reverts the draft and skips onSave', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const screen = render(
    <InlineCell
      value={7}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await userEvent.click(input)
  await userEvent.fill(input, '123')
  await userEvent.keyboard('{Escape}')

  // After Escape, the draft is reset to the original value (`7`), the input
  // blurs, and commit() runs but parse('7') === optimistic (7) → no save.
  await new Promise<void>((r) => setTimeout(r, 50))
  expect(onSave).not.toHaveBeenCalled()
  await expect.element(input).toHaveValue('7')
})

test('error from onSave resets the draft text to the original value', async () => {
  const onSave = vi.fn().mockRejectedValue(new Error('boom'))
  const screen = render(
    <InlineCell
      value={3}
      onSave={onSave}
      format={formatNum}
      parse={parseNum}
      aria-label="quantity"
    />,
  )

  const input = screen.getByLabelText('quantity')
  await userEvent.click(input)
  await userEvent.fill(input, '88')
  await userEvent.click(screen.container.ownerDocument.body)

  await vi.waitFor(() => {
    expect(onSave).toHaveBeenCalledTimes(1)
  })
  // After error, draft should be reset to '3'.
  await vi.waitFor(async () => {
    await expect.element(input).toHaveValue('3')
  })
})
