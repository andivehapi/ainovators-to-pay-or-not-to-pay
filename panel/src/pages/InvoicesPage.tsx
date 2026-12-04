import { useMemo, useState } from "react"
import { ArrowDownToLine, ArrowDownUp, ChevronLeft, ChevronRight, Search, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { formatDate, formatMoney, sortInvoices, type InvoiceStatus } from "../lib/invoices"
import type { Invoice } from "../types"
import { StatusBadge } from "../components/StatusBadge"

type SortKey = "supplier" | "number" | "date" | "amount"
export function InvoicesPage({ invoices, loading, onSelect, onExport, initialStatus = "all", initialQuery = "" }: { invoices: Invoice[]; loading: boolean; onSelect: (invoice: Invoice) => void; onExport: () => void; initialStatus?: InvoiceStatus; initialQuery?: string }) {
  const [status, setStatus] = useState<InvoiceStatus>(initialStatus)
  const [query, setQuery] = useState(initialQuery)
  const [currency, setCurrency] = useState("")
  const [dateFrom, setDateFrom] = useState("")
  const [dateTo, setDateTo] = useState("")
  const [sort, setSort] = useState<SortKey>("date")
  const [direction, setDirection] = useState<"asc" | "desc">("desc")
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const filtered = useMemo(() => {
    const searched = invoices.filter((invoice) => {
      if (status === "review" && invoice.disposition !== "not_pay" && !invoice.error) return false
      if (status === "pay" && (invoice.disposition !== "pay" || invoice.error)) return false
      if (status === "not_pay" && (invoice.disposition !== "not_pay" || invoice.error)) return false
      if (currency && (invoice.extraction.currency || "") !== currency) return false
      const date = invoice.extraction.issued_on || ""
      if (dateFrom && (!date || date < dateFrom)) return false
      if (dateTo && (!date || date > dateTo)) return false
      const text = [invoice.id, invoice.extraction.issuer?.name, invoice.extraction.number, invoice.extraction.issuer?.uid].filter(Boolean).join(" ").toLocaleLowerCase()
      return text.includes(query.trim().toLocaleLowerCase())
    })
    return sortInvoices(searched, sort, direction)
  }, [invoices, status, query, currency, dateFrom, dateTo, sort, direction])
  const counts = { all: invoices.length, review: invoices.filter((i) => i.disposition === "not_pay" || i.error).length, pay: invoices.filter((i) => i.disposition === "pay" && !i.error).length, not_pay: invoices.filter((i) => i.disposition === "not_pay" && !i.error).length }
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize))
  const safePage = Math.min(page, pageCount)
  const visible = filtered.slice((safePage - 1) * pageSize, safePage * pageSize)
  const currencies = [...new Set(invoices.map((i) => i.extraction.currency).filter((v): v is string => Boolean(v)))].sort()
  const tabs: { id: InvoiceStatus; label: string; count: number }[] = [{ id: "all", label: "All invoices", count: counts.all }, { id: "review", label: "Needs review", count: counts.review }, { id: "pay", label: "Ready to pay", count: counts.pay }, { id: "not_pay", label: "Do not pay", count: counts.not_pay }]
  const updateSort = (key: SortKey) => { if (sort === key) setDirection(direction === "asc" ? "desc" : "asc"); else { setSort(key); setDirection("asc") } }
  return <div className="page-content">
    <div className="page-heading"><div><div className="eyebrow">ACCOUNTS PAYABLE</div><h1>Invoices</h1><p>Search, filter and review extracted invoices and validation results.</p></div><Button variant="default" onClick={onExport} disabled={!invoices.length}><ArrowDownToLine size={16}/> Export CSV</Button></div>
    <div className="metric-grid compact-metrics">{tabs.filter((t) => t.id !== "review").map((t) => <button key={t.id} className={`mini-metric ${status === t.id ? "selected" : ""}`} onClick={() => { setStatus(t.id); setPage(1) }}><strong>{loading ? "—" : t.count}</strong><span>{t.label}</span></button>)}</div>
    <section className="card table-card">
      <div className="table-toolbar"><label className="table-search"><Search size={16}/><input aria-label="Search invoices" placeholder="Search supplier, invoice number or ID…" value={query} onChange={(e) => { setQuery(e.target.value); setPage(1) }}/>{query && <button onClick={() => setQuery("")} aria-label="Clear search"><X size={14}/></button>}<kbd>⌘ K</kbd></label><div className="filter-controls"><label>Status<select value={status} onChange={(e) => { setStatus(e.target.value as InvoiceStatus); setPage(1) }}><option value="all">All statuses</option><option value="review">Needs review</option><option value="pay">Ready to pay</option><option value="not_pay">Do not pay</option></select></label><label>Currency<select value={currency} onChange={(e) => { setCurrency(e.target.value); setPage(1) }}><option value="">All currencies</option>{currencies.map((code) => <option key={code}>{code}</option>)}</select></label><label className="date-control">From<input aria-label="Issue date from" type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1) }}/></label><label className="date-control">To<input aria-label="Issue date to" type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1) }}/></label></div></div>
      <div className="invoice-tabs" role="tablist" aria-label="Invoice status filter">{tabs.map((t) => <button key={t.id} role="tab" aria-selected={status === t.id} className={status === t.id ? "selected" : ""} onClick={() => { setStatus(t.id); setPage(1) }}>{t.label}<span>{t.count}</span></button>)}</div>
      <div className="table-scroll"><table className="invoice-table"><thead><tr><th className="checkbox-col"><input type="checkbox" aria-label="Select current page" onChange={(e) => document.querySelectorAll<HTMLInputElement>(".invoice-table tbody input[type=checkbox]").forEach((box) => { box.checked = e.target.checked })}/></th>{([["supplier", "Supplier"], ["number", "Invoice number"], ["date", "Issue date"], ["amount", "Amount"]] as [SortKey, string][]).map(([key, label]) => <th key={key}><button className="sort-button" onClick={() => updateSort(key)}>{label}<ArrowDownUp size={12}/></button></th>)}<th>Currency</th><th>Payment status</th><th>Failed checks</th><th/></tr></thead><tbody>
      {loading && <tr><td colSpan={9} className="table-message">Loading invoice data…</td></tr>}{!loading && visible.length === 0 && <tr><td colSpan={9} className="table-message">No invoices match these filters.</td></tr>}
      {visible.map((invoice) => <tr key={invoice.id} onClick={() => onSelect(invoice)} className="clickable-row"><td onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label={`Select invoice ${invoice.id}`}/></td><td><strong>{invoice.extraction.issuer?.name || "Unknown supplier"}</strong><small>ID: {invoice.id}</small></td><td>{invoice.extraction.number || "—"}</td><td>{formatDate(invoice.extraction.issued_on)}</td><td className="amount-cell">{formatMoney(invoice.extraction.total, invoice.extraction.currency)}</td><td>{invoice.extraction.currency || "—"}</td><td><StatusBadge invoice={invoice}/></td><td>{invoice.reasons?.length || (invoice.error ? 1 : 0)}</td><td className="more-cell">···</td></tr>)}
      </tbody></table></div>
      <footer className="table-footer"><span>Showing {filtered.length ? (safePage - 1) * pageSize + 1 : 0}–{Math.min(safePage * pageSize, filtered.length)} of {filtered.length} invoices</span><div className="pagination"><label>Rows per page<select value={pageSize} onChange={(e) => { setPageSize(Number(e.target.value)); setPage(1) }}><option value={10}>10</option><option value={25}>25</option><option value={50}>50</option></select></label><button aria-label="Previous page" disabled={safePage <= 1} onClick={() => setPage(safePage - 1)}><ChevronLeft size={16}/></button><strong>{safePage}</strong><span>of {pageCount}</span><button aria-label="Next page" disabled={safePage >= pageCount} onClick={() => setPage(safePage + 1)}><ChevronRight size={16}/></button></div></footer>
    </section>
  </div>
}
