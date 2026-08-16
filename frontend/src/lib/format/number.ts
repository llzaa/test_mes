const formatters = new Map<number, Intl.NumberFormat>()

function getFormatter(fractionDigits: number): Intl.NumberFormat {
  let f = formatters.get(fractionDigits)
  if (!f) {
    f = new Intl.NumberFormat('uk-UA', {
      useGrouping: true,
      minimumFractionDigits: fractionDigits,
      maximumFractionDigits: fractionDigits,
    })
    formatters.set(fractionDigits, f)
  }
  return f
}

export function formatNumber(value: number, fractionDigits = 2): string {
  return getFormatter(fractionDigits).format(value)
}

export function formatInteger(value: number): string {
  return getFormatter(0).format(value)
}

// Окремий форматер для кількостей: групування розрядів + 0..3 дробові з
// обрізанням нулів — щоб штуки лишались цілими ("10"), а кг/м не обрізались
// ("12,5"). Інший набір опцій (variable digits), тож власний форматер.
const quantityFormatter = new Intl.NumberFormat('uk-UA', {
  useGrouping: true,
  minimumFractionDigits: 0,
  maximumFractionDigits: 3,
})

export function formatQuantity(value: number): string {
  return quantityFormatter.format(value)
}
