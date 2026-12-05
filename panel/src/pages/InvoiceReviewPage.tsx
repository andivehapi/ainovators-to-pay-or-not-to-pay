import { useEffect } from "react"
import { ArrowLeft, ArrowUpRight, ChevronLeft, ChevronRight, FileScan, FileText, OctagonX, QrCode } from "lucide-react"
import { ExtractedFields, RuleList } from "../components/InvoiceDetails"
import { StatusBadge } from "../components/StatusBadge"
import { formatDate, formatMoney, isPay, reasonLong } from "../lib/invoices"
import { type Route, routeHref } from "../lib/route"
import type { Invoice, Split } from "../types"

export function InvoiceReviewPage({ invoice, loading, split, ids, backTo, onNavigate }: { invoice?: Invoice; loading: boolean; split: Split; ids: string[]; backTo: Route; onNavigate: (route: Route, replace?: boolean) => void }) {
  const index = invoice ? ids.indexOf(invoice.id) : -1
  const previous = index > 0 ? ids[index - 1] : undefined
  const next = index >= 0 && index < ids.length - 1 ? ids[index + 1] : undefined
  const go = (id?: string) => { if (id) onNavigate({ page: "invoice", id }, true) }

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (event.metaKey || event.ctrlKey || event.altKey || target.closest("input, select, textarea")) return
      if (event.key === "ArrowRight" || event.key === "j") { event.preventDefault(); go(next) }
      if (event.key === "ArrowLeft" || event.key === "k") { event.preventDefault(); go(previous) }
      if (event.key === "Escape") onNavigate(backTo)
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  })

  const back = <a className="text-link back-link" href={routeHref(backTo)} onClick={(e) => { e.preventDefault(); onNavigate(backTo) }}><ArrowLeft size={16} aria-hidden="true"/> Back to invoices</a>
  if (!invoice) return <div className="page-content">{back}<div className="empty-state">{loading ? "Loading invoice…" : "This invoice is not in the selected dataset."}</div></div>

  const x = invoice.extraction
  const pay = isPay(invoice)
  const failed = invoice.reasons || []
  const documentUrl = `/api/document/${split}/${encodeURIComponent(invoice.id)}`

  return <div className="page-content detail-page">
    <div className="detail-heading">
      <div>
        {back}
        <h1>{x.issuer?.name || "Unknown supplier"}</h1>
        <p className="detail-meta">
          <span>Invoice <strong className="mono">{x.number || "—"}</strong></span>
          <span>Issued {formatDate(x.issued_on)}</span>
          <span>Due {formatDate(x.due_on)}</span>
          <span>{invoice.kind === "ocr" ? <><FileScan size={14} aria-hidden="true"/> Scan, read with OCR</> : <><FileText size={14} aria-hidden="true"/> Digital PDF</>}</span>
        </p>
      </div>
      {index >= 0 && <div className="pager">
        <button className="button button-secondary" onClick={() => go(previous)} disabled={!previous} aria-keyshortcuts="ArrowLeft"><ChevronLeft size={16} aria-hidden="true"/> Previous</button>
        <span className="pager-position">{index + 1} <span>of</span> {ids.length}</span>
        <button className="button button-secondary" onClick={() => go(next)} disabled={!next} aria-keyshortcuts="ArrowRight">Next <ChevronRight size={16} aria-hidden="true"/></button>
      </div>}
    </div>

    <section className={`decision-panel ${invoice.error ? "error" : pay ? "pay" : "block"}`} aria-label="Decision">
      <div className="decision-main">
        <StatusBadge invoice={invoice} size="lg"/>
        <div>
          <p className="decision-amount">{formatMoney(x.total, x.currency)}</p>
          <p className="decision-summary">{invoice.error ? invoice.error : pay ? "All 12 rules passed. The invoice can be paid." : `Refused by ${failed.length} ${failed.length === 1 ? "rule" : "rules"}.`}</p>
        </div>
      </div>
      {failed.length > 0 && <ul className="decision-reasons">
        {failed.map((reason) => <li key={reason}><OctagonX size={17} aria-hidden="true"/>{reasonLong(reason)}</li>)}
      </ul>}
    </section>

    <div className="review-workspace">
      <div className="review-column">
        <section className="card" aria-labelledby="rules-title">
          <header className="card-heading"><div><h2 id="rules-title">Decision rules</h2><p>{invoice.error ? "The pipeline could not process this invoice, so no rule ran. It fails closed: not paid." : "The 12 rules that decide pay or don't pay, as applied to this invoice."}</p></div></header>
          <RuleList invoice={invoice}/>
        </section>

        <section className="card" aria-labelledby="fields-title">
          <header className="card-heading"><div><h2 id="fields-title">Extracted data</h2><p>Copied from the invoice by Apertus, then normalised and checked in code.</p></div>{invoice.qr && <span className="pill"><QrCode size={14} aria-hidden="true"/> QR-bill decoded</span>}</header>
          <ExtractedFields invoice={invoice}/>
        </section>
      </div>

      <section className="card document-card" aria-label="Original invoice">
        <header className="document-header">
          <span><FileText size={17} aria-hidden="true"/><strong>Original invoice</strong><small>{invoice.pages || "—"} {invoice.pages === 1 ? "page" : "pages"}</small></span>
          <a className="text-link" href={documentUrl} target="_blank" rel="noreferrer">Open <ArrowUpRight size={15} aria-hidden="true"/></a>
        </header>
        <iframe key={`${split}:${invoice.id}`} title={`Invoice ${invoice.id}`} src={`${documentUrl}#navpanes=0&view=FitH`} className="pdf-frame"/>
      </section>
    </div>
    <p className="keyboard-hint" aria-hidden="true"><span><kbd>←</kbd><kbd>→</kbd> previous or next invoice</span><span><kbd>Esc</kbd> back to the list</span></p>
  </div>
}
