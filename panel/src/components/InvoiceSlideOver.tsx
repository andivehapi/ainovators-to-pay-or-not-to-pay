import { type KeyboardEvent as ReactKeyboardEvent, type ReactNode, useEffect, useRef, useState } from "react"
import { ArrowUpRight, ChevronDown, ChevronUp, CircleCheck, FileScan, FileText, ListChecks, Maximize2, OctagonX, TextSearch, X } from "lucide-react"
import { formatDate, formatMoney, isPay, reasonLong } from "../lib/invoices"
import type { Invoice, Split } from "../types"
import { ExtractedFields, RuleList, ruleCounts } from "./InvoiceDetails"
import { StatusBadge } from "./StatusBadge"

type Tab = "document" | "rules" | "data"
const TABS: Tab[] = ["document", "rules", "data"]
const TAB_KEY = "elsinore.slideOverTab"

/**
 * The invoice beside its list: decision and reasons on top, then the original PDF, the 12 rules
 * and the extracted data in tabs. Non-modal on wide screens, so another row can be clicked while
 * it is open. ↑/↓ step through the list, 1–3 switch tabs, Esc closes.
 */
export function InvoiceSlideOver({ invoice, split, ids, onSelect, onClose, onOpenFull }: { invoice: Invoice; split: Split; ids: string[]; onSelect: (id: string) => void; onClose: () => void; onOpenFull: () => void }) {
  const panel = useRef<HTMLElement>(null)
  // The tab stays while stepping through invoices, so a reviewer can walk the list in one view.
  const [tab, setTab] = useState<Tab>(() => (TABS.includes(sessionStorage.getItem(TAB_KEY) as Tab) ? sessionStorage.getItem(TAB_KEY) as Tab : "document"))
  const chooseTab = (next: Tab, focus = false) => {
    sessionStorage.setItem(TAB_KEY, next)
    setTab(next)
    if (focus) window.requestAnimationFrame(() => document.getElementById(`slide-over-tab-${next}`)?.focus())
  }
  const index = ids.indexOf(invoice.id)
  const previous = index > 0 ? ids[index - 1] : undefined
  const next = index >= 0 && index < ids.length - 1 ? ids[index + 1] : undefined

  useEffect(() => { panel.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement
      if (event.metaKey || event.ctrlKey || event.altKey || target.closest("input, select, textarea")) return
      if (event.key === "Escape") { event.preventDefault(); onClose() }
      else if ((event.key === "ArrowDown" || event.key === "j") && next) { event.preventDefault(); onSelect(next) }
      else if ((event.key === "ArrowUp" || event.key === "k") && previous) { event.preventDefault(); onSelect(previous) }
      else if (["1", "2", "3"].includes(event.key)) { event.preventDefault(); chooseTab(TABS[Number(event.key) - 1]) }
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  })
  // Arrow keys move between tabs while a tab has focus (the WAI-ARIA tabs pattern).
  const onTabKey = (event: ReactKeyboardEvent) => {
    const at = TABS.indexOf(tab)
    if (event.key === "ArrowRight") { event.preventDefault(); chooseTab(TABS[(at + 1) % TABS.length], true) }
    if (event.key === "ArrowLeft") { event.preventDefault(); chooseTab(TABS[(at + TABS.length - 1) % TABS.length], true) }
  }

  const x = invoice.extraction
  const failed = invoice.reasons || []
  const counts = ruleCounts(invoice)
  const tone = invoice.error ? "error" : isPay(invoice) ? "pay" : "block"
  const documentUrl = `/api/document/${split}/${encodeURIComponent(invoice.id)}`
  const tabLabel: Record<Tab, ReactNode> = {
    document: <><FileText size={15} aria-hidden="true"/>Document<span className="tab-count">{invoice.pages || 1}&thinsp;p</span></>,
    rules: <><ListChecks size={15} aria-hidden="true"/>Rules{!invoice.error && <span className={`tab-count ${counts.failed ? "fail" : "pass"}`}>{counts.failed} failed</span>}</>,
    data: <><TextSearch size={15} aria-hidden="true"/><span className="tab-long">Extracted data</span><span className="tab-short" aria-hidden="true">Data</span></>,
  }

  return <aside ref={panel} className="slide-over" role="dialog" aria-modal="false" aria-labelledby="slide-over-title" tabIndex={-1}>
    <header className="slide-over-header">
      <div className="slide-over-title">
        <h2 id="slide-over-title">{x.issuer?.name || "Unknown supplier"}</h2>
        <p className="slide-over-meta">
          <span>Invoice <span className="mono">{x.number || "—"}</span></span>
          <span>Issued {formatDate(x.issued_on)}</span>
          <span>{invoice.kind === "ocr" ? <><FileScan size={14} aria-hidden="true"/> Scan</> : <><FileText size={14} aria-hidden="true"/> Digital PDF</>}</span>
        </p>
      </div>
      <div className="slide-over-nav">
        {index >= 0 && <>
          <button className="icon-button" onClick={() => previous && onSelect(previous)} disabled={!previous} aria-label="Previous invoice" title="Previous invoice (↑)"><ChevronUp size={18}/></button>
          <span className="slide-over-position" aria-live="polite">{index + 1} <span>of</span> {ids.length}</span>
          <button className="icon-button" onClick={() => next && onSelect(next)} disabled={!next} aria-label="Next invoice" title="Next invoice (↓)"><ChevronDown size={18}/></button>
          <span className="slide-over-divider" aria-hidden="true"/>
        </>}
        <button className="icon-button" onClick={onClose} aria-label="Close" title="Close (Esc)"><X size={18}/></button>
      </div>
    </header>

    <section className={`slide-over-decision ${tone}`} aria-label="Decision">
      <div className="slide-over-verdict">
        <StatusBadge invoice={invoice} size="lg"/>
        <strong className="slide-over-amount">{formatMoney(x.total, x.currency)}</strong>
        <span className="slide-over-due">Due {formatDate(x.due_on)}</span>
      </div>
      {failed.length > 0
        ? <ul className="slide-over-reasons">{failed.map((reason) => <li key={reason}><OctagonX size={16} aria-hidden="true"/>{reasonLong(reason)}</li>)}</ul>
        : <p className="slide-over-pass"><CircleCheck size={16} aria-hidden="true"/>No rule refused this invoice{counts.notApplicable ? ` (${counts.passed} passed, ${counts.notApplicable} not applicable)` : ""}.</p>}
      {invoice.error && <p className="slide-over-error">Pipeline error: <span className="mono">{invoice.error}</span></p>}
    </section>

    <div className="slide-over-tabs" role="tablist" aria-label="Invoice details">
      {TABS.map((id, i) => <button key={id} id={`slide-over-tab-${id}`} role="tab" aria-selected={tab === id} aria-controls={`slide-over-panel-${id}`} tabIndex={tab === id ? 0 : -1} className={tab === id ? "active" : ""} onClick={() => chooseTab(id)} onKeyDown={onTabKey} title={`${id === "data" ? "Extracted data" : id[0].toUpperCase() + id.slice(1)} (${i + 1})`}>{tabLabel[id]}</button>)}
    </div>

    <div className="slide-over-body">
      {tab === "document" && <div id="slide-over-panel-document" role="tabpanel" aria-labelledby="slide-over-tab-document" className="slide-over-document">
        {/* Phone browsers do not draw PDFs inside a page, so they get a plain link above the frame. */}
        <a className="document-fallback" href={documentUrl} target="_blank" rel="noreferrer"><FileText size={16} aria-hidden="true"/>Open the {invoice.pages || 1}-page PDF<ArrowUpRight size={14} aria-hidden="true"/></a>
        <iframe key={`${split}:${invoice.id}`} title={`Invoice ${invoice.id}`} src={`${documentUrl}#navpanes=0&view=FitH`}/>
      </div>}
      {tab === "rules" && <div id="slide-over-panel-rules" role="tabpanel" aria-labelledby="slide-over-tab-rules" className="slide-over-scroll" tabIndex={0}>
        {invoice.error && <p className="slide-over-note">The pipeline could not process this invoice, so no rule ran. It fails closed: not paid.</p>}
        <RuleList invoice={invoice}/>
      </div>}
      {tab === "data" && <div id="slide-over-panel-data" role="tabpanel" aria-labelledby="slide-over-tab-data" className="slide-over-scroll" tabIndex={0}>
        <p className="slide-over-note">Copied from the invoice by Apertus, then normalised and checked in code.</p>
        <ExtractedFields invoice={invoice}/>
      </div>}
    </div>

    <footer className="slide-over-footer">
      <span className="keyboard-hint" aria-hidden="true"><span><kbd>↑</kbd><kbd>↓</kbd> invoice</span><span><kbd>1</kbd>–<kbd>3</kbd> tab</span><span><kbd>Esc</kbd> close</span></span>
      <span className="slide-over-actions">
        <a className="button button-secondary button-sm" href={documentUrl} target="_blank" rel="noreferrer">PDF <ArrowUpRight size={14} aria-hidden="true"/></a>
        <button className="button button-primary button-sm" onClick={onOpenFull}><Maximize2 size={14} aria-hidden="true"/> Full review</button>
      </span>
    </footer>
  </aside>
}
