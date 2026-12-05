import { useEffect, useMemo, useRef, useState } from "react"
import { ArrowDown, ArrowDownToLine, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, FileScan, QrCode, Search, X } from "lucide-react"
import { ReasonChips } from "../components/ReasonChip"
import { InvoiceSlideOver } from "../components/InvoiceSlideOver"
import { StatusBadge } from "../components/StatusBadge"
import { formatDate, formatMoney, isPay, reasonCounts, reasonShort, type SortKey, sortInvoices, type StatusFilter } from "../lib/invoices"
import { type Navigate, type Route, routeHref, useSlideOver } from "../lib/route"
import type { Invoice, Split } from "../types"

type ListRoute = Extract<Route, { page: "invoices" }>
const PAGE_SIZE = 15

export function InvoicesPage({ invoices, loading, split, route, onNavigate, onListChange }: { invoices: Invoice[]; loading: boolean; split: Split; route: ListRoute; onNavigate: Navigate; onListChange: (ids: string[]) => void }) {
  const { status, reason, query } = route
  const [draft, setDraft] = useState(query)
  const [currency, setCurrency] = useState("")
  const [sort, setSort] = useState<SortKey>("status")
  const [direction, setDirection] = useState<"asc" | "desc">("asc")
  const [page, setPage] = useState(1)
  const searchRef = useRef<HTMLInputElement>(null)
  const slideOver = useSlideOver(route, onNavigate)

  // Filters live in the URL, so a filtered list can be bookmarked and the back button restores it.
  const update = (changes: Partial<ListRoute>) => { setPage(1); onNavigate({ ...route, ...changes }, true) }
  useEffect(() => { setDraft(query) }, [query])
  useEffect(() => {
    if (draft === query) return
    const timer = window.setTimeout(() => update({ query: draft }), 200)
    return () => window.clearTimeout(timer)
  })
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") { event.preventDefault(); searchRef.current?.focus() }
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [])

  const byStatus = (filter: StatusFilter) => (invoice: Invoice) => filter === "all" || (filter === "pay" ? isPay(invoice) : !isPay(invoice))
  const counts = { all: invoices.length, pay: invoices.filter(isPay).length, not_pay: invoices.filter((i) => !isPay(i)).length }
  const filtered = useMemo(() => {
    const search = query.trim().toLocaleLowerCase()
    const rows = invoices.filter((invoice) => {
      if (!byStatus(status)(invoice)) return false
      if (reason && !invoice.reasons?.includes(reason)) return false
      if (currency && (invoice.extraction.currency || "") !== currency) return false
      if (!search) return true
      return [invoice.id, invoice.extraction.issuer?.name, invoice.extraction.number, invoice.extraction.issuer?.uid, invoice.extraction.payment?.iban]
        .filter(Boolean).join(" ").toLocaleLowerCase().includes(search)
    })
    return sortInvoices(rows, sort, direction)
  }, [invoices, status, reason, currency, query, sort, direction])
  const filteredIds = useMemo(() => filtered.map((invoice) => invoice.id), [filtered])
  useEffect(() => { onListChange(filteredIds) }, [filteredIds, onListChange])
  // Keep the open invoice's row on screen while ↑/↓ step through the list.
  useEffect(() => {
    const index = filteredIds.indexOf(slideOver.openId)
    if (index < 0) return
    setPage(Math.floor(index / PAGE_SIZE) + 1)
    window.requestAnimationFrame(() => document.querySelector(`[data-row-id="${CSS.escape(slideOver.openId)}"]`)?.scrollIntoView({ block: "nearest" }))
  }, [slideOver.openId, filteredIds])

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, pageCount)
  const visible = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const currencies = [...new Set(invoices.map((i) => i.extraction.currency).filter((v): v is string => Boolean(v)))].sort()
  const reasons = reasonCounts(invoices)
  const tabs: { id: StatusFilter; label: string }[] = [{ id: "all", label: "All" }, { id: "not_pay", label: "Don't pay" }, { id: "pay", label: "Pay" }]
  const hasFilters = Boolean(reason || currency || query)
  const updateSort = (key: SortKey) => {
    setPage(1)
    if (sort === key) setDirection(direction === "asc" ? "desc" : "asc")
    else { setSort(key); setDirection(key === "amount" || key === "date" ? "desc" : "asc") }
  }
  const columns: [SortKey, string, string?][] = [["supplier", "Supplier", "col-supplier"], ["number", "Invoice no.", "col-number"], ["date", "Issued", "col-issued"], ["amount", "Amount", "col-amount num"], ["status", "Decision", "col-decision"]]
  const open = (invoice: Invoice) => slideOver.open(invoice.id)
  const openInvoice = slideOver.openId ? invoices.find((invoice) => invoice.id === slideOver.openId) : undefined

  return <div className="page-content">
    <div className="page-heading">
      <div><p className="eyebrow">{split === "test" ? "Test set" : "Training set"}</p><h1>Invoices</h1><p className="lede">Every invoice with the pipeline's decision and the rules it failed.</p></div>
      <a className="button button-secondary" href={`/api/export?split=${split}`} aria-disabled={!invoices.length}><ArrowDownToLine size={16} aria-hidden="true"/> Export CSV</a>
    </div>

    <section className="card table-card">
      <div className="table-toolbar">
        <div className="segmented" role="tablist" aria-label="Decision">
          {tabs.map((tab) => <button key={tab.id} role="tab" aria-selected={status === tab.id} className={status === tab.id ? "active" : ""} onClick={() => update({ status: tab.id, reason: tab.id === "not_pay" ? reason : "" })}>{tab.label}<span className="count">{loading ? "—" : counts[tab.id]}</span></button>)}
        </div>
        <label className="search-field">
          <Search size={17} aria-hidden="true"/>
          <input ref={searchRef} type="search" aria-label="Search invoices" placeholder="Supplier, invoice no., UID, IBAN…" value={draft} onChange={(e) => setDraft(e.target.value)}/>
          {draft ? <button type="button" className="icon-button" onClick={() => { setDraft(""); update({ query: "" }) }} aria-label="Clear search"><X size={15}/></button> : <kbd aria-hidden="true">⌘K</kbd>}
        </label>
        <label className="select-field"><span>Reason</span>
          <select value={reason} onChange={(e) => update({ reason: e.target.value, status: e.target.value ? "not_pay" : status })}>
            <option value="">Any reason</option>
            {reasons.map(([key, count]) => <option key={key} value={key}>{reasonShort(key)} ({count})</option>)}
          </select>
        </label>
        <label className="select-field"><span>Currency</span>
          <select value={currency} onChange={(e) => { setCurrency(e.target.value); setPage(1) }}>
            <option value="">All</option>
            {currencies.map((code) => <option key={code}>{code}</option>)}
          </select>
        </label>
        {hasFilters && <button className="text-link" onClick={() => { setCurrency(""); setDraft(""); update({ reason: "", query: "" }) }}>Clear filters</button>}
      </div>

      <div className="table-scroll">
        <table className="data-table invoice-table card-rows">
          <thead><tr>
            {columns.map(([key, label, className]) => {
              const active = sort === key
              const Icon = !active ? ArrowUpDown : direction === "asc" ? ArrowUp : ArrowDown
              return <th key={key} scope="col" className={className} aria-sort={active ? (direction === "asc" ? "ascending" : "descending") : "none"}>
                <button className={`sort-button ${active ? "active" : ""}`} onClick={() => updateSort(key)}>{label}<Icon size={13} aria-hidden="true"/></button>
              </th>
            })}
            <th scope="col" className="col-reasons">Reasons</th>
            <th scope="col" className="col-source"><span className="sr-only">Source</span></th>
          </tr></thead>
          <tbody>
            {loading && <tr><td colSpan={7} className="table-message">Loading invoices…</td></tr>}
            {!loading && visible.length === 0 && <tr><td colSpan={7} className="table-message">No invoices match these filters.</td></tr>}
            {!loading && visible.map((invoice) => <tr key={invoice.id} data-row-id={invoice.id} className={`clickable-row ${invoice.id === slideOver.openId ? "selected" : ""}`} aria-selected={invoice.id === slideOver.openId} onClick={() => open(invoice)}>
              <td className="col-supplier"><a className="row-link" href={routeHref({ ...route, open: invoice.id })} onClick={(e) => { e.preventDefault(); e.stopPropagation(); open(invoice) }}>{invoice.extraction.issuer?.name || "Unknown supplier"}</a><small className="cell-sub mono">{invoice.id}</small></td>
              <td className="col-number mono">{invoice.extraction.number || <span className="muted">—</span>}</td>
              <td className="col-issued nowrap">{formatDate(invoice.extraction.issued_on)}</td>
              <td className="col-amount num strong nowrap">{formatMoney(invoice.extraction.total, invoice.extraction.currency)}</td>
              <td className="col-decision"><StatusBadge invoice={invoice}/></td>
              <td className="col-reasons"><ReasonChips reasons={invoice.reasons}/></td>
              <td className="col-source source-cell">
                {invoice.kind === "ocr" && <span title="Scanned invoice, read with OCR"><FileScan size={16} aria-label="Scanned"/></span>}
                {invoice.qr && <span title="Swiss QR-bill decoded"><QrCode size={16} aria-label="QR-bill"/></span>}
              </td>
            </tr>)}
          </tbody>
        </table>
      </div>
      <footer className="table-footer">
        <span>{filtered.length ? `${(safePage - 1) * PAGE_SIZE + 1}–${Math.min(safePage * PAGE_SIZE, filtered.length)} of ${filtered.length}` : "0"} invoices</span>
        <div className="pagination">
          <button className="icon-button" aria-label="Previous page" disabled={safePage <= 1} onClick={() => setPage(safePage - 1)}><ChevronLeft size={18}/></button>
          <span>Page {safePage} of {pageCount}</span>
          <button className="icon-button" aria-label="Next page" disabled={safePage >= pageCount} onClick={() => setPage(safePage + 1)}><ChevronRight size={18}/></button>
        </div>
      </footer>
    </section>
    {openInvoice && <InvoiceSlideOver invoice={openInvoice} split={split} ids={filteredIds} onSelect={slideOver.open} onClose={slideOver.close} onOpenFull={() => onNavigate({ page: "invoice", id: openInvoice.id })}/>}
  </div>
}
