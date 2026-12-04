import type { Invoice } from "../types"

export type InvoiceStatus = "all" | "review" | "pay" | "not_pay"

export const reasonLabels: Record<string, string> = {
  iban_invalid_or_missing: "IBAN is missing or invalid",
  uid_invalid_or_missing: "Supplier UID is absent or did not pass validation",
  vendor_unknown: "Supplier is not in the vendor register",
  blacklisted: "Supplier is on the blocklist",
  amount_missing: "Gross total could not be extracted from this invoice",
  iban_not_vendors: "IBAN differs from the registered supplier account",
  already_paid: "This invoice appears to have been paid already",
  vat_total_mismatch: "Printed VAT does not reconcile with the total",
}

export const checkLabels: Record<string, string> = {
  iban_valid: "IBAN format and checksum", uid_valid: "Swiss UID checksum",
  vendor_known: "Supplier in vendor register", blacklisted: "Supplier or account blocklist",
  dates_ok: "Due date follows issue date", totals_ok: "Gross total is at least subtotal",
  vat_balance_ok: "Printed VAT reconciles with total", vat_amounts_ok: "Printed VAT rate matches amount",
  iban_matches: "IBAN matches supplier record", name_matches: "Supplier name matches record",
  address_matches: "Address matches supplier record", already_paid: "Previously paid invoice",
}

export const invoiceNeedsReview = (invoice: Invoice) => invoice.disposition === "not_pay" || Boolean(invoice.error)

export function formatDate(date?: string | null) {
  if (!date) return "—"
  const parsed = new Date(`${date}T00:00:00`)
  return Number.isNaN(parsed.getTime()) ? date : new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" }).format(parsed)
}

export function formatMoney(amount?: number | null, currency?: string | null) {
  if (amount == null) return "—"
  try { return new Intl.NumberFormat("de-CH", { style: "currency", currency: currency || "CHF", maximumFractionDigits: 2 }).format(amount) }
  catch { return `${currency || "CHF"} ${amount.toFixed(2)}` }
}

export function invoiceStatus(invoice: Invoice) {
  return invoice.error ? "Error" : invoice.disposition === "not_pay" ? "Needs review" : "Ready to pay"
}

export function filterInvoices(invoices: Invoice[], status: InvoiceStatus, query: string, currency: string, from: string, to: string) {
  const search = query.trim().toLocaleLowerCase()
  return invoices.filter((invoice) => {
    if (status === "review" && !invoiceNeedsReview(invoice)) return false
    if (status === "pay" && (invoice.disposition !== "pay" || invoice.error)) return false
    if (status === "not_pay" && (invoice.disposition !== "not_pay" || invoice.error)) return false
    if (currency && invoice.extraction.currency !== currency) return false
    const issued = invoice.extraction.issued_on || ""
    if (from && issued && issued < from) return false
    if (to && issued && issued > to) return false
    if (search && ![invoice.id, invoice.extraction.issuer?.name, invoice.extraction.number, invoice.extraction.issuer?.uid].filter(Boolean).join(" ").toLocaleLowerCase().includes(search)) return false
    return true
  })
}

export function sortInvoices(invoices: Invoice[], key: "supplier" | "number" | "date" | "amount", direction: "asc" | "desc") {
  const multiplier = direction === "asc" ? 1 : -1
  return [...invoices].sort((a, b) => {
    const left = key === "supplier" ? (a.extraction.issuer?.name || "") : key === "number" ? (a.extraction.number || "") : key === "date" ? (a.extraction.issued_on || "") : (a.extraction.total ?? Number.NEGATIVE_INFINITY)
    const right = key === "supplier" ? (b.extraction.issuer?.name || "") : key === "number" ? (b.extraction.number || "") : key === "date" ? (b.extraction.issued_on || "") : (b.extraction.total ?? Number.NEGATIVE_INFINITY)
    return (typeof left === "number" && typeof right === "number" ? left - right : String(left).localeCompare(String(right))) * multiplier
  })
}
