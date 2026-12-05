import type { Invoice } from "../types"

export type StatusFilter = "all" | "pay" | "not_pay"
export type RuleStatus = "pass" | "fail" | "na"
export type RuleGroup = "Supplier" | "Payment" | "Amounts & VAT" | "Document"

type Checks = Record<string, unknown>

/**
 * The refusal rules of src/elsinore/decide.py, in its order. An invoice fails a rule exactly when
 * the pipeline saved that reason, so the panel can never disagree with the submitted decision.
 * `checked` says whether the rule had the data it needs (an IBAN can only match a vendor's record
 * when the vendor has one on file).
 */
export const RULES: {
  reason: string
  group: RuleGroup
  short: string
  passLabel: string
  failLabel: string
  checked: (c: Checks) => boolean
}[] = [
  { reason: "iban_invalid_or_missing", group: "Payment", short: "Invalid IBAN", passLabel: "IBAN present and valid", failLabel: "IBAN is missing or fails its checksum", checked: () => true },
  { reason: "uid_invalid_or_missing", group: "Supplier", short: "Invalid UID", passLabel: "Swiss UID present and valid", failLabel: "Supplier UID is missing or fails its checksum", checked: () => true },
  { reason: "vendor_unknown", group: "Supplier", short: "Unknown supplier", passLabel: "Supplier is in the vendor register", failLabel: "Supplier is not in Elsinore's vendor register", checked: () => true },
  { reason: "blacklisted", group: "Supplier", short: "Blocklisted", passLabel: "Supplier is not on the blocklist", failLabel: "Supplier is on the blocklist", checked: (c) => c.blacklisted != null },
  { reason: "amount_missing", group: "Amounts & VAT", short: "No total", passLabel: "Invoice total found", failLabel: "No invoice total could be read", checked: () => true },
  { reason: "iban_not_vendors", group: "Payment", short: "IBAN mismatch", passLabel: "IBAN matches the supplier's account", failLabel: "IBAN differs from the supplier's registered account", checked: (c) => c.iban_matches != null },
  { reason: "already_paid", group: "Payment", short: "Already paid", passLabel: "Not paid before", failLabel: "This invoice has already been paid", checked: (c) => c.already_paid != null },
  { reason: "number_missing", group: "Document", short: "No invoice number", passLabel: "Invoice number found", failLabel: "No invoice number on the document", checked: (c) => c.number_present != null },
  { reason: "vat_not_added", group: "Amounts & VAT", short: "VAT not added", passLabel: "VAT is added to the total", failLabel: "VAT is printed but not added to the total", checked: (c) => c.vat_not_added != null },
  { reason: "vat_amount_mismatch", group: "Amounts & VAT", short: "VAT amount mismatch", passLabel: "VAT amount explains the total", failLabel: "Printed VAT does not equal total minus net", checked: (c) => c.vat_amount_mismatch != null },
  { reason: "vat_rate_impossible", group: "Amounts & VAT", short: "Impossible VAT rate", passLabel: "VAT rate within Swiss rates", failLabel: "Implied VAT rate is above the 8.1% Swiss maximum", checked: (c) => c.vat_rate != null },
  { reason: "vat_total_mismatch", group: "Amounts & VAT", short: "VAT doesn't reconcile", passLabel: "VAT breakdown reconciles", failLabel: "Printed VAT breakdown does not reconcile with the totals", checked: (c) => c.vat_balance_ok != null },
]

const ruleByReason = new Map(RULES.map((rule) => [rule.reason, rule]))
export const RULE_GROUPS: RuleGroup[] = ["Supplier", "Payment", "Amounts & VAT", "Document"]

/** Reasons set outside decide.py: run.py refuses an invoice it could not process (fails closed). */
const OTHER_REASONS: Record<string, { short: string; long: string }> = {
  processing_failed: { short: "Processing failed", long: "The invoice could not be processed, so it is not paid" },
}
export const reasonShort = (reason: string) => ruleByReason.get(reason)?.short ?? OTHER_REASONS[reason]?.short ?? humanize(reason)
export const reasonLong = (reason: string) => ruleByReason.get(reason)?.failLabel ?? OTHER_REASONS[reason]?.long ?? humanize(reason)
export const humanize = (key: string) => key.replaceAll("_", " ").replace(/^\w/, (c) => c.toUpperCase())

export function ruleStatus(invoice: Invoice, reason: string): RuleStatus {
  if (invoice.reasons?.includes(reason)) return "fail"
  // A failed invoice has no checks: no rule ran, so none passed.
  if (invoice.error) return "na"
  const rule = ruleByReason.get(reason)
  return rule && !rule.checked(invoice.checks || {}) ? "na" : "pass"
}

/**
 * Signals the pipeline records but does not decide on. `good` is the healthy value. A signal with
 * `neutral` is shown in grey with that label when it is not `good`, not as a warning: on the 400
 * training invoices a name or address that differs from the register is a typo on 31 and 24
 * invoices that must be paid, and on none that must be refused.
 */
export const SIGNALS: { key: string; label: string; good: boolean; neutral?: string }[] = [
  { key: "name_matches", label: "Supplier name matches the register", good: true, neutral: "Supplier name spelled differently from the register" },
  { key: "address_matches", label: "Supplier address matches the register", good: true, neutral: "Supplier address spelled differently from the register" },
  { key: "currency_matches_history", label: "Currency matches earlier invoices", good: true },
  { key: "dates_ok", label: "Due date follows the issue date", good: true },
  { key: "totals_ok", label: "Total is at least the net amount", good: true },
]

export const isPay = (invoice: Invoice) => invoice.disposition === "pay" && !invoice.error

export function formatDate(date?: string | null) {
  if (!date) return "—"
  const parsed = new Date(`${date}T00:00:00`)
  return Number.isNaN(parsed.getTime()) ? date : new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" }).format(parsed)
}

export function formatMoney(amount?: number | null, currency?: string | null) {
  if (amount == null) return "—"
  if (!currency) return new Intl.NumberFormat("de-CH", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(amount)
  try { return new Intl.NumberFormat("de-CH", { style: "currency", currency, maximumFractionDigits: 2 }).format(amount) }
  catch { return `${currency} ${amount.toFixed(2)}` }
}

export function formatCompactMoney(amount: number, currency: string) {
  try { return new Intl.NumberFormat("en-CH", { style: "currency", currency, currencyDisplay: "code", notation: "compact", maximumFractionDigits: 1 }).format(amount) }
  catch { return `${currency} ${Math.round(amount)}` }
}

export const percent = (part: number, whole: number) => (whole ? Math.round((part / whole) * 100) : 0)

/** Sum of totals per currency, largest first; invoices without a currency or total are left out. */
export function totalsByCurrency(invoices: Invoice[]) {
  const sums = new Map<string, number>()
  for (const invoice of invoices) {
    const { currency, total } = invoice.extraction
    if (currency && total != null) sums.set(currency, (sums.get(currency) || 0) + total)
  }
  return [...sums.entries()].sort((a, b) => b[1] - a[1])
}

export function reasonCounts(invoices: Invoice[]) {
  const counts = new Map<string, number>()
  invoices.forEach((invoice) => invoice.reasons?.forEach((reason) => counts.set(reason, (counts.get(reason) || 0) + 1)))
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}

export type SortKey = "supplier" | "number" | "date" | "amount" | "status"

export function sortInvoices(invoices: Invoice[], key: SortKey, direction: "asc" | "desc") {
  const multiplier = direction === "asc" ? 1 : -1
  const value = (invoice: Invoice): string | number => {
    if (key === "supplier") return invoice.extraction.issuer?.name || ""
    if (key === "number") return invoice.extraction.number || ""
    if (key === "date") return invoice.extraction.issued_on || ""
    if (key === "status") return isPay(invoice) ? 1 : 0
    return invoice.extraction.total ?? Number.NEGATIVE_INFINITY
  }
  return [...invoices].sort((a, b) => {
    const left = value(a)
    const right = value(b)
    const order = typeof left === "number" && typeof right === "number" ? left - right : String(left).localeCompare(String(right))
    return order * multiplier || a.id.localeCompare(b.id)
  })
}

export const initials = (name?: string | null) =>
  (name || "?").split(/\s+/).filter(Boolean).map((part) => part[0]).join("").slice(0, 2).toUpperCase()
