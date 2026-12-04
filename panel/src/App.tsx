import { useEffect, useMemo, useState, type ReactNode } from "react"
import {
  ArrowDownToLine,
  ArrowUpRight,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  Clock3,
  FileText,
  Inbox,
  Menu,
  Search,
  ShieldCheck,
  X,
} from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import type { Invoice, InvoiceResponse } from "./types"

type Filter = "all" | "review" | "pay" | "not_pay"
type FieldEvidence = { date?: string; label: string; printed_date?: string; printed_value?: string; value?: number }
type InvoiceRecovery = {
  extraction: Invoice["extraction"]
  checks: Invoice["checks"]
  disposition: Invoice["disposition"]
  reasons: string[]
  evidence: Record<string, FieldEvidence>
}

const reasonLabels: Record<string, string> = {
  iban_invalid_or_missing: "IBAN is missing or invalid",
  uid_invalid_or_missing: "Supplier UID is absent or did not pass validation",
  vendor_unknown: "Supplier is not in the vendor register",
  blacklisted: "Supplier is on the blocklist",
  amount_missing: "Gross total could not be extracted from this invoice",
  iban_not_vendors: "IBAN differs from the registered supplier account",
  already_paid: "This invoice appears to have been paid already",
  vat_total_mismatch: "Printed VAT does not reconcile with the total",
}

const checkLabels: Record<string, string> = {
  iban_valid: "IBAN format and checksum",
  uid_valid: "Swiss UID checksum",
  vendor_known: "Supplier in vendor register",
  blacklisted: "Supplier or account blocklist",
  dates_ok: "Due date follows issue date",
  totals_ok: "Gross total is at least subtotal",
  vat_balance_ok: "Printed VAT reconciles with total",
  vat_amounts_ok: "Printed VAT rate matches amount",
  iban_matches: "IBAN matches supplier record",
  name_matches: "Supplier name matches record",
  address_matches: "Address matches supplier record",
  already_paid: "Previously paid invoice",
}

function dateLabel(date?: string | null) {
  if (!date) return "Date not found"
  const parsed = new Date(`${date}T00:00:00`)
  return Number.isNaN(parsed.getTime())
    ? date
    : new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "numeric" }).format(parsed)
}

function money(amount?: number | null, currency?: string | null) {
  if (amount === null || amount === undefined) return "Amount unavailable"
  try {
    return new Intl.NumberFormat("de-CH", {
      style: "currency",
      currency: currency || "CHF",
      maximumFractionDigits: 2,
    }).format(amount)
  } catch {
    return `${currency || "CHF"} ${amount.toFixed(2)}`
  }
}

function needsReview(invoice: Invoice) {
  return invoice.disposition === "not_pay" || Boolean(invoice.error)
}

function statusLabel(invoice: Invoice) {
  if (invoice.error) return "Run error"
  return invoice.disposition === "not_pay" ? "Hold for review" : "Ready to pay"
}

function Status({ invoice, compact = false }: { invoice: Invoice; compact?: boolean }) {
  const isError = Boolean(invoice.error)
  const isHold = invoice.disposition === "not_pay"
  const Icon = isError ? CircleAlert : isHold ? CircleAlert : CircleCheck
  return (
    <Badge className={`status-badge ${isError ? "status-error" : isHold ? "status-hold" : "status-ready"}`}>
      <Icon size={compact ? 12 : 14} strokeWidth={2.1} />
      {compact ? (isError ? "Error" : isHold ? "Review" : "Pay") : statusLabel(invoice)}
    </Badge>
  )
}

function Field({ label, children, mono = false, note }: { label: string; children?: ReactNode; mono?: boolean; note?: string }) {
  return (
    <div className="field-row">
      <span className="field-label">{label}</span>
      <span className={`field-value ${mono ? "mono" : ""}`}>{children || "—"}</span>
      {note && <span className="field-note">{note}</span>}
    </div>
  )
}

function App() {
  const [split, setSplit] = useState<"train" | "test">("test")
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [source, setSource] = useState("")
  const [selectedId, setSelectedId] = useState("")
  const [filter, setFilter] = useState<Filter>("all")
  const [query, setQuery] = useState("")
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [mobileDetail, setMobileDetail] = useState(false)
  const [recoveries, setRecoveries] = useState<Record<string, InvoiceRecovery>>({})
  const [recoveringKey, setRecoveringKey] = useState("")

  useEffect(() => {
    let alive = true
    setLoading(true)
    setError("")
    fetch(`/api/invoices?split=${split}`)
      .then(async (response) => {
        if (!response.ok) throw new Error(`Could not load invoices (${response.status}).`)
        return (await response.json()) as InvoiceResponse
      })
      .then((data) => {
        if (!alive) return
        setInvoices(data.invoices)
        setSource(data.source)
        setSelectedId((current) => data.invoices.some((item) => item.id === current) ? current : data.invoices[0]?.id || "")
      })
      .catch((reason: Error) => alive && setError(reason.message))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [split])

  const counts = useMemo(() => ({
    all: invoices.length,
    review: invoices.filter(needsReview).length,
    pay: invoices.filter((item) => item.disposition === "pay" && !item.error).length,
    not_pay: invoices.filter((item) => item.disposition === "not_pay" && !item.error).length,
    errors: invoices.filter((item) => Boolean(item.error)).length,
  }), [invoices])

  const filtered = useMemo(() => invoices.filter((invoice) => {
    if (filter === "review" && !needsReview(invoice)) return false
    if (filter === "pay" && (invoice.disposition !== "pay" || invoice.error)) return false
    if (filter === "not_pay" && (invoice.disposition !== "not_pay" || invoice.error)) return false
    const text = [invoice.id, invoice.extraction.issuer?.name, invoice.extraction.number, invoice.extraction.issuer?.uid]
      .filter(Boolean).join(" ").toLowerCase()
    return text.includes(query.trim().toLowerCase())
  }), [invoices, filter, query])

  const selected = invoices.find((invoice) => invoice.id === selectedId)
  const selectedIndex = filtered.findIndex((invoice) => invoice.id === selectedId)
  const recoveryKey = selected ? `${split}:${selected.id}` : ""
  const recovery = recoveries[recoveryKey]

  useEffect(() => {
    if (!selectedId || recoveries[`${split}:${selectedId}`]) return
    let active = true
    const key = `${split}:${selectedId}`
    setRecoveringKey(key)
    fetch(`/api/recover/${split}/${selectedId}`)
      .then(async (response) => {
        if (!response.ok) return null
        return (await response.json()) as InvoiceRecovery
      })
      .then((result) => {
        if (!active || !result) return
        setRecoveries((current) => ({ ...current, [key]: result }))
        setInvoices((current) => current.map((invoice) => invoice.id === selectedId ? {
          ...invoice,
          extraction: result.extraction,
          checks: result.checks,
          disposition: result.disposition,
          reasons: result.reasons,
        } : invoice))
      })
      .catch(() => undefined)
      .finally(() => {
        if (active) setRecoveringKey((current) => current === key ? "" : current)
      })
    return () => { active = false }
  }, [split, selectedId, recoveries])

  useEffect(() => {
    if (!filtered.some((invoice) => invoice.id === selectedId)) {
      setSelectedId(filtered[0]?.id || "")
    }
  }, [filtered, selectedId])

  useEffect(() => {
    function focusSearch(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        document.querySelector<HTMLInputElement>('input[aria-label="Search invoices"]')?.focus()
      }
    }
    window.addEventListener("keydown", focusSearch)
    return () => window.removeEventListener("keydown", focusSearch)
  }, [])

  function selectInvoice(invoice: Invoice) {
    setSelectedId(invoice.id)
    setMobileDetail(true)
  }

  function stepSelection(direction: number) {
    if (!filtered.length) return
    const next = Math.min(Math.max(selectedIndex + direction, 0), filtered.length - 1)
    setSelectedId(filtered[next].id)
  }

  function exportCsv() {
    window.location.href = `/api/export?split=${split}`
  }

  const tabs: { id: Filter; label: string; count: number }[] = [
    { id: "all", label: "All invoices", count: counts.all },
    { id: "review", label: "Needs review", count: counts.review },
    { id: "pay", label: "Ready to pay", count: counts.pay },
    { id: "not_pay", label: "Do not pay", count: counts.not_pay },
  ]

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true"><span></span><span></span><span></span></div>
          <div><div className="brand-name">Elsinore</div><div className="brand-caption">RESEARCH AG · BASEL</div></div>
          <Button variant="ghost" size="icon" className="sidebar-collapse" aria-label="Toggle navigation"><Menu size={18} /></Button>
        </div>
        <div className="workspace-switcher">
          <div className="workspace-avatar">ER</div>
          <div className="workspace-copy"><strong>Finance workspace</strong><small>Accounts payable</small></div>
          <ChevronDown size={15} className="muted-icon" />
        </div>
        <div className="nav-section-label">WORKSPACE</div>
        <nav className="side-nav" aria-label="Primary">
          <a className="nav-item active" href="#invoices"><Inbox size={17} /><span>Invoice desk</span><span className="nav-count">{counts.review}</span></a>
          <a className="nav-item" href="#invoices" onClick={() => setFilter("all")}><FileText size={17} /><span>All invoices</span></a>
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note"><ShieldCheck size={16} /><div><strong>Decision support</strong><small>Checks are rule based and reviewable.</small></div></div>
          <div className="user-profile"><div className="user-avatar">EG</div><div className="user-copy"><strong>Edin G.</strong><small>Finance reviewer</small></div><ChevronDown size={15} /></div>
        </div>
      </aside>

      <main className="workspace" id="invoices">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} /><strong>Invoice desk</strong></div>
          <div className="topbar-actions">
            <div className="dataset-picker-wrap">
              <span className="dataset-label">DATASET</span>
              <select aria-label="Choose invoice dataset" value={split} onChange={(event) => setSplit(event.target.value as "train" | "test")}>
                <option value="test">Test · 200 invoices</option>
                <option value="train">Training · 400 invoices</option>
              </select>
              <ChevronDown size={14} />
            </div>
            <span className="topbar-divider" />
            <Button variant="ghost" size="icon" aria-label="Help"><CircleHelp size={18} /></Button>
            <div className="top-user-avatar">EG</div>
          </div>
        </header>

        <section className="page-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow"><span className="eyebrow-dot" /> ACCOUNTS PAYABLE</div>
              <h1>Invoice desk</h1>
              <p>Review extracted details and payment checks before the next step.</p>
            </div>
            <Button variant="secondary" onClick={exportCsv} disabled={!invoices.length}><ArrowDownToLine size={16} /> Export CSV</Button>
          </div>

          <section className="summary-strip" aria-label="Invoice summary">
            <div className="summary-cell summary-total"><span className="summary-label">IN THIS DATASET</span><strong>{loading ? "—" : counts.all}</strong><small>processed invoices</small></div>
            <div className="summary-cell"><span className="summary-label"><i className="summary-dot amber" /> NEEDS REVIEW</span><strong>{loading ? "—" : counts.review}</strong><small>held or incomplete</small></div>
            <div className="summary-cell"><span className="summary-label"><i className="summary-dot green" /> READY TO PAY</span><strong>{loading ? "—" : counts.pay}</strong><small>no refusal rule triggered</small></div>
            <div className="summary-cell"><span className="summary-label"><i className="summary-dot red" /> DO NOT PAY</span><strong>{loading ? "—" : counts.not_pay}</strong><small>one or more checks failed</small></div>
            <div className="summary-footnote"><Clock3 size={14} /> Latest saved run</div>
          </section>

          {counts.errors > 0 && <div className="run-warning"><CircleAlert size={16} /><span><strong>{counts.errors} invoice{counts.errors === 1 ? " has" : "s have"} a processing error.</strong> Review the source and rerun before relying on its payment status.</span></div>}

          <section className={`review-layout ${mobileDetail ? "show-detail" : ""}`}>
            <div className="queue-panel">
              <div className="queue-heading"><div><h2>Invoices <span>{filtered.length}</span></h2><p>Sorted by review priority</p></div></div>
              <div className="queue-search"><Search size={16} /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search supplier, number or ID" aria-label="Search invoices" />{query && <button aria-label="Clear search" onClick={() => setQuery("")}><X size={14} /></button>}<kbd>⌘ K</kbd></div>
              <div className="filter-tabs" role="tablist" aria-label="Filter invoices">
                {tabs.map((tab) => <button key={tab.id} role="tab" aria-selected={filter === tab.id} className={filter === tab.id ? "selected" : ""} onClick={() => setFilter(tab.id)}>{tab.label}<span>{tab.count}</span></button>)}
              </div>
              <div className="queue-list" aria-label="Invoice queue">
                {loading && <div className="queue-empty"><div className="loading-mark" /><strong>Loading invoices</strong><span>Reading saved results…</span></div>}
                {!loading && error && <div className="queue-empty"><CircleAlert size={24} /><strong>Could not load the invoice run</strong><span>{error}</span></div>}
                {!loading && !error && filtered.length === 0 && <div className="queue-empty"><Search size={22} /><strong>No matching invoices</strong><span>Try another search or filter.</span></div>}
                {!loading && filtered.map((invoice) => {
                  const active = invoice.id === selectedId
                  return <button key={invoice.id} className={`invoice-row ${active ? "active" : ""}`} onClick={() => selectInvoice(invoice)} aria-current={active ? "true" : undefined}>
                    <div className="invoice-row-top"><span className="supplier-name">{invoice.extraction.issuer?.name || "Unknown supplier"}</span><Status invoice={invoice} compact /></div>
                    <div className="invoice-row-middle"><span>{invoice.extraction.number ? `Invoice ${invoice.extraction.number}` : invoice.id}</span><span>{dateLabel(invoice.extraction.issued_on)}</span></div>
                    <div className="invoice-row-bottom"><span className="invoice-total">{money(invoice.extraction.total, invoice.extraction.currency)}</span><span>{invoice.reasons?.length ? `${invoice.reasons.length} check${invoice.reasons.length === 1 ? "" : "s"} failed` : invoice.error ? "Processing failed" : "Checks passed"}</span></div>
                  </button>
                })}
              </div>
              <div className="queue-footer"><span>Showing {filtered.length ? selectedIndex + 1 : 0} of {filtered.length}</span><div><Button variant="outline" size="icon" aria-label="Previous invoice" disabled={selectedIndex <= 0} onClick={() => stepSelection(-1)}><ChevronLeft size={16} /></Button><Button variant="outline" size="icon" aria-label="Next invoice" disabled={selectedIndex < 0 || selectedIndex >= filtered.length - 1} onClick={() => stepSelection(1)}><ChevronRight size={16} /></Button></div></div>
            </div>

            <div className="detail-panel">
              <div className="detail-toolbar"><button className="mobile-back" onClick={() => setMobileDetail(false)}><ChevronLeft size={16} /> Back to invoices</button><span className="detail-id">{selected?.id || "Select an invoice"}</span><div className="detail-toolbar-actions">{selected && <a className="document-quick-open" href={`/api/document/${split}/${selected.id}`} target="_blank" rel="noreferrer"><FileText size={14} /> View PDF</a>}<Button variant="ghost" size="icon" aria-label="Previous invoice" disabled={selectedIndex <= 0} onClick={() => stepSelection(-1)}><ChevronLeft size={16} /></Button><Button variant="ghost" size="icon" aria-label="Next invoice" disabled={selectedIndex < 0 || selectedIndex >= filtered.length - 1} onClick={() => stepSelection(1)}><ChevronRight size={16} /></Button></div></div>
              {selected ? <div className="detail-scroll">
                <div className="decision-block">
                  <div className="decision-top"><Status invoice={selected} /><span className="decision-meta">{selected.kind === "qr" ? "QR invoice" : selected.kind === "ocr" ? "OCR processed" : "Saved analysis"}{selected.pages ? ` · ${selected.pages} pages` : ""}</span></div>
                  <h2>{selected.disposition === "not_pay" || selected.error ? "Pause before payment" : "No payment checks failed"}</h2>
                  <p>{selected.error ? "This invoice could not be processed completely. Verify the source document and rerun the pipeline." : selected.reasons?.length ? "The checks below found issues that need a person’s review." : "The available payment checks passed. Confirm the invoice details before proceeding."}</p>
                  {Boolean(selected.reasons?.length) && <div className="reason-list">{selected.reasons?.map((reason) => <div className="reason-line" key={reason}><CircleAlert size={15} /><span>{reasonLabels[reason] || reason.replaceAll("_", " ")}</span></div>)}</div>}
                  {selected.error && <div className="error-detail">{selected.error}</div>}
                </div>

                <div className="detail-section">
                  <div className="section-title"><h3>Invoice details</h3><span>EXTRACTED</span></div>
                  <div className="field-grid">
                    <Field label="Invoice number" mono note={recovery?.evidence.number ? `OCR label “${recovery.evidence.number.label}” · ${recovery.evidence.number.printed_value}` : undefined}>{selected.extraction.number}</Field>
                    <Field label="Issued on" note={recovery?.evidence.issued_on ? `OCR label “${recovery.evidence.issued_on.label}” · printed ${recovery.evidence.issued_on.printed_date}` : undefined}>{selected.extraction.issued_on ? dateLabel(selected.extraction.issued_on) : recoveringKey === recoveryKey ? "Reading invoice text…" : "Date not found"}</Field>
                    <Field label="Due on" note={recovery?.evidence.due_on ? `OCR label “${recovery.evidence.due_on.label}” · ${recovery.evidence.due_on.printed_value}` : undefined}>{dateLabel(selected.extraction.due_on)}</Field>
                    <Field label="Currency">{selected.extraction.currency}</Field>
                    <Field label="Subtotal">{money(selected.extraction.subtotal, selected.extraction.currency)}</Field>
                    <Field label="Total due" note={recovery?.evidence.total ? `OCR label “${recovery.evidence.total.label}” · ${recovery.evidence.total.printed_value}` : undefined}>{money(selected.extraction.total, selected.extraction.currency)}</Field>
                  </div>
                </div>

                <div className="detail-section">
                  <div className="section-title"><h3>Supplier</h3><span>REGISTER CHECK</span></div>
                  <div className="field-grid">
                    <Field label="Legal name">{selected.extraction.issuer?.name}</Field>
                    <Field label="Swiss UID" mono>{selected.extraction.issuer?.uid}</Field>
                    <Field label="Address" >{[selected.extraction.issuer?.address?.street, selected.extraction.issuer?.address?.house_number].filter(Boolean).join(" ")}</Field>
                    <Field label="City / postal code">{[selected.extraction.issuer?.address?.zip, selected.extraction.issuer?.address?.city].filter(Boolean).join(" ")}</Field>
                  </div>
                </div>

                <div className="detail-section">
                  <div className="section-title"><h3>Payment</h3><span>DESTINATION</span></div>
                  <div className="field-grid">
                    <Field label="IBAN" mono>{selected.extraction.payment?.iban}</Field>
                    <Field label="Payment reference" mono>{selected.extraction.payment?.reference}</Field>
                  </div>
                </div>

                <div className="detail-section checks-section">
                  <div className="section-title"><h3>Payment checks</h3><span>RULE BASED</span></div>
                  {selected.checks && Object.keys(selected.checks).length > 0 ? <div className="check-list">{Object.entries(selected.checks).filter(([key, value]) => checkLabels[key] && typeof value === "boolean").map(([key, result]) => <div className="check-row" key={key}><span className={`check-icon ${result ? "pass" : "fail"}`}>{result ? <Check size={13} /> : <X size={13} />}</span><span>{checkLabels[key]}</span><strong className={result ? "pass-text" : "fail-text"}>{result ? "Passed" : "Failed"}</strong></div>)}</div> : <div className="checks-empty"><CircleHelp size={16} /> No detailed checks were saved for this run.</div>}
                  {Array.isArray(selected.checks?.vat_evidence) && selected.checks.vat_evidence.length > 0 && <div className="vat-evidence"><span>VAT evidence from invoice</span>{selected.checks.vat_evidence.map((line, index) => <code key={`${line}-${index}`}>{String(line)}</code>)}</div>}
                  <p className="checks-footnote"><ShieldCheck size={14} /> Automated checks support review; they do not authorize a payment.</p>
                </div>
              </div> : <div className="detail-empty"><div className="empty-icon"><FileText size={22} /></div><h2>Choose an invoice</h2><p>Select an item in the queue to inspect its extraction, checks and source document.</p></div>}
            </div>

            <div className="document-panel">
              <div className="document-header"><div><div className="document-title"><FileText size={16} /><h3>Source document</h3></div><span>{selected ? selected.id + ".pdf" : "Original invoice"}</span></div><Button asChild variant="ghost" size="icon" aria-label="Open document in new tab"><a href={selected ? `/api/document/${split}/${selected.id}` : undefined} target="_blank" rel="noreferrer"><ArrowUpRight size={17} /></a></Button></div>
              {selected ? <iframe key={`${split}-${selected.id}`} className="pdf-frame" title={`Source invoice ${selected.id}`} src={`/api/document/${split}/${selected.id}#view=FitH`} /> : <div className="document-empty"><div className="document-placeholder"><FileText size={38} strokeWidth={1.2} /><span>PDF PREVIEW</span></div><p>Select an invoice to view the original document.</p></div>}
              <div className="document-caption"><span><span className="document-led" /> Original file · read only</span><span>{selected?.pages ? `${selected.pages} pages` : "PDF"}</span></div>
            </div>
          </section>
          <footer className="page-footer"><span>Source: {source || "saved invoice results"}</span><span>Elsinore Research AG <i /> Basel, Switzerland</span></footer>
        </section>
      </main>
    </div>
  )
}

export default App
