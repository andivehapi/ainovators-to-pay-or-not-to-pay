import { AlertCircle, ArrowRight, CheckCircle2, CircleX, Clock3, FileText } from "lucide-react"
import { formatMoney, invoiceNeedsReview, reasonLabels } from "../lib/invoices"
import type { Invoice } from "../types"

export function OverviewPage({ invoices, loading, onOpenInvoices }: { invoices: Invoice[]; loading: boolean; onOpenInvoices: () => void }) {
  const ready = invoices.filter((i) => i.disposition === "pay" && !i.error).length
  const review = invoices.filter(invoiceNeedsReview).length
  const refused = invoices.filter((i) => i.disposition === "not_pay" && !i.error).length
  const held = Math.max(0, invoices.length - ready)
  const issueCounts = new Map<string, number>()
  invoices.forEach((invoice) => invoice.reasons?.forEach((reason) => issueCounts.set(reason, (issueCounts.get(reason) || 0) + 1)))
  const issues = [...issueCounts.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5)
  const amounts = invoices.reduce<Record<string, number>>((acc, item) => { const c = item.extraction.currency || "Other"; if (item.extraction.total != null) acc[c] = (acc[c] || 0) + item.extraction.total; return acc }, {})
  const collection = Object.entries(amounts).sort((a, b) => b[1] - a[1])
  const stats = [
    { label: "Processed invoices", value: invoices.length, icon: FileText, tone: "neutral" },
    { label: "Ready to pay", value: ready, icon: CheckCircle2, tone: "green" },
    { label: "Needs review", value: review, icon: Clock3, tone: "amber" },
    { label: "Do not pay", value: refused, icon: CircleX, tone: "red" },
  ]
  return <div className="page-content">
    <div className="page-heading"><div><div className="eyebrow">ACCOUNTS PAYABLE</div><h1>Overview</h1><p>Invoice processing and payment eligibility at a glance.</p></div><button className="button button-primary" onClick={onOpenInvoices}>Review invoices <ArrowRight size={15} /></button></div>
    <div className="metric-grid">{stats.map(({ label, value, icon: Icon, tone }) => <article className="metric-card" key={label}><div className={`metric-icon ${tone}`}><Icon size={18} /></div><div><strong>{loading ? "—" : value}</strong><span>{label}</span></div></article>)}</div>
    <div className="overview-grid">
      <section className="card eligibility-card"><div className="card-heading"><div><h2>Payment eligibility</h2><p>Current disposition across the selected dataset.</p></div></div><div className="eligibility-body"><div className="donut" style={{ "--ready": `${invoices.length ? ready / invoices.length * 100 : 0}%` } as React.CSSProperties}><div><strong>{invoices.length ? Math.round(ready / invoices.length * 100) : 0}%</strong><small>ready to pay</small></div></div><div className="legend"><div><i className="legend-dot ready"/><span>Ready to pay</span><strong>{ready}</strong></div><div><i className="legend-dot review"/><span>Held or needs review</span><strong>{held}</strong></div><p className="legend-caption">Includes invoices blocked by failed checks and processing errors.</p></div></div></section>
      <section className="card issues-card"><div className="card-heading"><div><h2>Top validation issues</h2><p>Most common review blockers in this dataset.</p></div><AlertCircle size={17} /></div>{issues.length ? <div className="issue-list">{issues.map(([key, count]) => <div className="issue-row" key={key}><span className="issue-icon"><AlertCircle size={15}/></span><span>{reasonLabels[key] || key.replaceAll("_", " ")}</span><strong>{count}</strong></div>)}</div> : <div className="empty-state">No validation issues in this dataset.</div>}</section>
      <section className="card totals-card"><div className="card-heading"><div><h2>Extracted invoice value</h2><p>Sum of available gross totals, grouped by currency.</p></div></div>{collection.length ? collection.map(([code, value]) => <div className="currency-total" key={code}><span>{code}</span><strong>{formatMoney(value, code)}</strong></div>) : <div className="empty-state">No invoice totals were extracted.</div>}<p className="data-note">Totals include only values present in the extracted invoice data.</p></section>
      <section className="card queue-preview"><div className="card-heading"><div><h2>Priority review</h2><p>Invoices with failed checks or processing errors.</p></div><button className="text-button" onClick={onOpenInvoices}>View all <ArrowRight size={14}/></button></div>{invoices.filter(invoiceNeedsReview).slice(0, 4).map((invoice) => <button className="preview-row" key={invoice.id} onClick={onOpenInvoices}><span className="preview-initial">{(invoice.extraction.issuer?.name || "?").slice(0, 1)}</span><span className="preview-main"><strong>{invoice.extraction.issuer?.name || "Unknown supplier"}</strong><small>Invoice {invoice.extraction.number || "—"}</small></span><strong className="preview-amount">{formatMoney(invoice.extraction.total, invoice.extraction.currency)}</strong><ArrowRight size={14}/></button>)}{!review && <div className="empty-state">Your review queue is clear.</div>}</section>
    </div>
  </div>
}
