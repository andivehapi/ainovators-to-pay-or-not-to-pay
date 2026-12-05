import { ArrowRight, CircleCheck, FileText, OctagonX, QrCode, ScanText, Scale, Sparkles } from "lucide-react"
import { InvoiceSlideOver } from "../components/InvoiceSlideOver"
import { ReasonChips } from "../components/ReasonChip"
import { StatusBadge } from "../components/StatusBadge"
import { formatCompactMoney, formatMoney, isPay, percent, reasonCounts, reasonLong, reasonShort, totalsByCurrency } from "../lib/invoices"
import { invoicesRoute, type Navigate, type Route, routeHref, useSlideOver } from "../lib/route"
import type { Invoice, Split } from "../types"

const PIPELINE = [
  { Icon: ScanText, title: "Read the PDF", text: "Its text layer, or PaddleOCR for scans" },
  { Icon: QrCode, title: "Decode the QR-bill", text: "IBAN, amount and reference" },
  { Icon: Sparkles, title: "Apertus 70B extracts", text: "Fields copied exactly as printed" },
  { Icon: Scale, title: "12 deterministic rules", text: "Check digits, registers, VAT maths" },
  { Icon: CircleCheck, title: "Pay or don't pay", text: "Every refusal names its reason" },
]

export function OverviewPage({ invoices, loading, split, route, onNavigate }: { invoices: Invoice[]; loading: boolean; split: Split; route: Extract<Route, { page: "overview" }>; onNavigate: Navigate }) {
  const slideOver = useSlideOver(route, onNavigate)
  const pay = invoices.filter(isPay)
  const blocked = invoices.filter((invoice) => !isPay(invoice))
  const scans = invoices.filter((invoice) => invoice.kind === "ocr").length
  const qrBills = invoices.filter((invoice) => invoice.qr).length
  const reasons = reasonCounts(invoices)
  const maxReason = reasons[0]?.[1] || 1
  const stopped = totalsByCurrency(blocked)
  const cleared = totalsByCurrency(pay)
  const openInvoice = slideOver.openId ? invoices.find((invoice) => invoice.id === slideOver.openId) : undefined
  const largestStopped = [...blocked].sort((a, b) => (b.extraction.total ?? 0) - (a.extraction.total ?? 0)).slice(0, 5)
  const link = (to: Route) => ({ href: routeHref(to), onClick: (e: React.MouseEvent) => { e.preventDefault(); onNavigate(to) } })
  const value = (n: number | string) => (loading ? "—" : n)
  const money = (sums: [string, number][], verb: string) => (loading || !sums.length ? "" : `${sums.map(([code, sum]) => formatCompactMoney(sum, code)).join(", ")} ${verb}`)

  return <div className="page-content">
    <div className="page-heading">
      <div>
        <p className="eyebrow">{split === "test" ? "Test set" : "Training set"}</p>
        <h1>To pay or not to pay</h1>
        <p className="lede">{loading ? "Loading invoices…" : `${invoices.length} supplier invoices, read by Apertus and checked against Elsinore's records.`}</p>
      </div>
      <a className="button button-primary" {...link(invoicesRoute({ status: "not_pay" }))}>Review refusals <ArrowRight size={16} aria-hidden="true"/></a>
    </div>

    <section className="kpi-grid" aria-label="Key figures">
      <Kpi icon={<FileText size={18}/>} tone="neutral" label="Invoices decided" value={value(invoices.length)} note={loading ? "" : `${scans} scans, ${invoices.length - scans} digital PDFs`}/>
      <Kpi icon={<CircleCheck size={18}/>} tone="pay" label="Pay" value={value(pay.length)} share={loading ? "" : `${percent(pay.length, invoices.length)}%`} note={money(cleared, "cleared")} {...link(invoicesRoute({ status: "pay" }))}/>
      <Kpi icon={<OctagonX size={18}/>} tone="block" label="Don't pay" value={value(blocked.length)} share={loading ? "" : `${percent(blocked.length, invoices.length)}%`} note={money(stopped, "stopped")} {...link(invoicesRoute({ status: "not_pay" }))}/>
      <Kpi icon={<QrCode size={18}/>} tone="neutral" label="QR-bills decoded" value={value(qrBills)} share={loading ? "" : `${percent(qrBills, invoices.length)}%`} note="Payment slip read directly"/>
    </section>

    <div className="overview-grid">
      <section className="card" aria-labelledby="reasons-title">
        <header className="card-heading">
          <div><h2 id="reasons-title">Why invoices were stopped</h2><p>Refusals per rule. An invoice can fail more than one rule; select a rule to see its invoices.</p></div>
        </header>
        {loading ? <div className="empty-state">Loading…</div> : reasons.length ? <ol className="reason-bars">
          {reasons.map(([reason, count]) => <li key={reason}>
            <a className="reason-bar" {...link(invoicesRoute({ status: "not_pay", reason }))} title={reasonLong(reason)}>
              <span className="reason-bar-label">{reasonShort(reason)}</span>
              <span className="reason-bar-track" aria-hidden="true"><span style={{ width: `${(count / maxReason) * 100}%` }}/></span>
              <strong className="reason-bar-count">{count}</strong>
            </a>
          </li>)}
        </ol> : <div className="empty-state">No invoice was refused.</div>}
      </section>

      <section className="card" aria-labelledby="pipeline-title">
        <header className="card-heading"><div><h2 id="pipeline-title">How each invoice is decided</h2><p>Same steps, same answer, every run.</p></div></header>
        <div className="split-bar" role="img" aria-label={`${pay.length} pay, ${blocked.length} don't pay`}>
          <span className="pay" style={{ flexGrow: pay.length || 0.0001 }}>{!loading && `${pay.length} pay`}</span>
          <span className="block" style={{ flexGrow: blocked.length || 0.0001 }}>{!loading && `${blocked.length} don't pay`}</span>
        </div>
        <ol className="pipeline">
          {PIPELINE.map(({ Icon, title, text }, index) => <li key={title}>
            <span className="pipeline-icon"><Icon size={17} aria-hidden="true"/></span>
            <span><strong>{index + 1}. {title}</strong><small>{text}</small></span>
          </li>)}
        </ol>
      </section>
    </div>

    <section className="card" aria-labelledby="largest-title">
      <header className="card-heading">
        <div><h2 id="largest-title">Largest invoices stopped</h2><p>The highest amounts the rules refused to pay, with the reason.</p></div>
        <a className="text-link" {...link(invoicesRoute({ status: "not_pay" }))}>All refusals <ArrowRight size={15} aria-hidden="true"/></a>
      </header>
      <div className="table-scroll">
        <table className="data-table card-rows">
          <thead><tr><th scope="col">Supplier</th><th scope="col">Reasons</th><th scope="col">Decision</th><th scope="col" className="num">Amount</th></tr></thead>
          <tbody>
            {loading && <tr><td colSpan={4} className="table-message">Loading…</td></tr>}
            {largestStopped.map((invoice) => <tr key={invoice.id} data-row-id={invoice.id} className={`clickable-row ${invoice.id === slideOver.openId ? "selected" : ""}`} aria-selected={invoice.id === slideOver.openId} onClick={() => slideOver.open(invoice.id)}>
              <td className="col-supplier"><a className="row-link" href={routeHref({ ...route, open: invoice.id })} onClick={(e) => { e.preventDefault(); e.stopPropagation(); slideOver.open(invoice.id) }}>{invoice.extraction.issuer?.name || "Unknown supplier"}</a><small className="cell-sub">Invoice {invoice.extraction.number || "—"}, {invoice.kind === "ocr" ? "scanned" : "digital PDF"}</small></td>
              <td className="col-reasons"><ReasonChips reasons={invoice.reasons} max={3}/></td>
              <td className="col-decision"><StatusBadge invoice={invoice}/></td>
              <td className="col-amount num strong nowrap">{formatMoney(invoice.extraction.total, invoice.extraction.currency)}</td>
            </tr>)}
          </tbody>
        </table>
      </div>
    </section>
    {openInvoice && <InvoiceSlideOver invoice={openInvoice} split={split} ids={largestStopped.map((invoice) => invoice.id)} onSelect={slideOver.open} onClose={slideOver.close} onOpenFull={() => onNavigate({ page: "invoice", id: openInvoice.id })}/>}
  </div>
}

function Kpi({ icon, tone, label, value, share, note, href, onClick }: { icon: React.ReactNode; tone: "neutral" | "pay" | "block"; label: string; value: number | string; share?: string; note: string; href?: string; onClick?: (e: React.MouseEvent) => void }) {
  const body = <>
    <span className="kpi-top"><span className={`kpi-icon ${tone}`} aria-hidden="true">{icon}</span><span className="kpi-label">{label}</span></span>
    <strong className="kpi-value">{value}{share && <small>{share}</small>}</strong>
    <span className="kpi-note">{note || "\u00a0"}</span>
  </>
  return href ? <a className="kpi-card interactive" href={href} onClick={onClick}>{body}</a> : <article className="kpi-card">{body}</article>
}
