import { useEffect, useMemo, useState } from "react"
import { AlertCircle, ChevronDown, CircleHelp, FileText, RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Sidebar, type Page } from "./components/Sidebar"
import { InvoicesPage } from "./pages/InvoicesPage"
import { InvoiceReviewPage } from "./pages/InvoiceReviewPage"
import { OverviewPage } from "./pages/OverviewPage"
import { invoiceNeedsReview } from "./lib/invoices"
import type { Invoice, InvoiceRecovery, InvoiceResponse } from "./types"

function App() {
  const [split, setSplit] = useState<"train" | "test">("test")
  const [page, setPage] = useState<Page>("overview")
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [source, setSource] = useState("")
  const [selectedId, setSelectedId] = useState("")
  const [supplierSearch, setSupplierSearch] = useState("")
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [recovery, setRecovery] = useState<InvoiceRecovery>()
  const [recoveryLoading, setRecoveryLoading] = useState(false)
  const [reloadVersion, setReloadVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError(""); setRecovery(undefined)
    fetch(`/api/invoices?split=${split}`, { signal: controller.signal })
      .then(async (response) => { if (!response.ok) throw new Error(`Could not load invoices (${response.status}).`); return response.json() as Promise<InvoiceResponse> })
      .then((data) => { setInvoices(data.invoices); setSource(data.source); setSelectedId((id) => data.invoices.some((item) => item.id === id) ? id : data.invoices[0]?.id || "") })
      .catch((reason: Error) => { if (reason.name !== "AbortError") setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [split, reloadVersion])

  const selected = invoices.find((item) => item.id === selectedId)
  const reviewQueue = useMemo(() => invoices.filter(invoiceNeedsReview), [invoices])
  const recoveryKey = `${split}:${selectedId}`
  useEffect(() => {
    if (!selected || page !== "detail") return
    const controller = new AbortController()
    setRecovery(undefined); setRecoveryLoading(true)
    fetch(`/api/recover/${split}/${selected.id}`, { signal: controller.signal })
      .then(async (response) => response.ok ? response.json() as Promise<InvoiceRecovery> : undefined)
      .then((result) => { if (result) { setRecovery(result); setInvoices((items) => items.map((item) => item.id === selected.id ? { ...item, extraction: result.extraction, checks: result.checks, disposition: result.disposition, reasons: result.reasons } : item)) } })
      .catch(() => undefined)
      .finally(() => { if (!controller.signal.aborted) setRecoveryLoading(false) })
    return () => controller.abort()
  }, [recoveryKey, page])

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        document.querySelector<HTMLInputElement>('input[aria-label="Search invoices"]')?.focus()
      }
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [])

  const exportCsv = () => { window.location.href = `/api/export?split=${split}` }
  const goToReview = (invoice: Invoice) => { setSelectedId(invoice.id); setPage("detail") }
  const reviewPosition = Math.max(1, reviewQueue.findIndex((item) => item.id === selectedId) + 1)
  const stepReview = (offset: number) => {
    const index = reviewQueue.findIndex((item) => item.id === selectedId)
    const next = Math.max(0, Math.min(index + offset, reviewQueue.length - 1))
    if (reviewQueue[next]) setSelectedId(reviewQueue[next].id)
  }
  const suppliers = [...new Set(invoices.map((i) => i.extraction.issuer?.name).filter((name): name is string => Boolean(name)))].sort((a, b) => a.localeCompare(b))
  const title: Record<Page, string> = { overview: "Overview", invoices: "Invoices", review: "Review queue", detail: "Review invoice", suppliers: "Suppliers", rules: "Validation rules" }
  return <div className="app-shell">
    <Sidebar page={page} onNavigate={setPage} reviewCount={reviewQueue.length}/>
    <main className="workspace">
      <header className="topbar"><div className="breadcrumbs"><span>Workspace</span><b>/</b><strong>{title[page]}</strong></div><div className="topbar-actions"><label className="dataset-picker"><span>Dataset</span><select aria-label="Choose invoice dataset" value={split} onChange={(e) => setSplit(e.target.value as "train" | "test")}><option value="test">Test · {split === "test" ? invoices.length : 200} invoices</option><option value="train">Training · {split === "train" ? invoices.length : 400} invoices</option></select><ChevronDown size={14}/></label><Button variant="ghost" size="icon" aria-label="Help" title="About this panel"><CircleHelp size={18}/></Button><div className="top-user-avatar">EG</div></div></header>
      {error && <div className="global-error"><AlertCircle size={17}/><span>{error}</span><button onClick={() => setReloadVersion((value) => value + 1)}>Retry <RefreshCw size={13}/></button></div>}
      {page === "overview" && <OverviewPage invoices={invoices} loading={loading} onOpenInvoices={() => setPage("invoices")}/>}
      {(page === "invoices" || page === "review") && <InvoicesPage key={page} invoices={page === "review" ? reviewQueue : invoices} loading={loading} onSelect={goToReview} onExport={exportCsv} initialStatus={page === "review" ? "review" : "all"} initialQuery={page === "invoices" ? supplierSearch : ""}/>}
      {page === "detail" && <InvoiceReviewPage invoice={selected} split={split} recovery={recovery} loading={recoveryLoading} position={reviewPosition} total={reviewQueue.length} onBack={() => setPage("invoices")} onStep={stepReview}/>}
      {page === "suppliers" && <div className="page-content"><div className="page-heading"><div><div className="eyebrow">ACCOUNTS PAYABLE</div><h1>Suppliers</h1><p>Supplier names and invoice volume from the selected dataset.</p></div></div><section className="card simple-list">{suppliers.map((name) => { const rows = invoices.filter((i) => i.extraction.issuer?.name === name); return <button key={name} className="supplier-list-row" onClick={() => { setSupplierSearch(name); setPage("invoices"); }}><span className="preview-initial">{name.slice(0,1)}</span><strong>{name}</strong><span>{rows.length} invoice{rows.length === 1 ? "" : "s"}</span><span>{rows.filter(invoiceNeedsReview).length} need review</span></button> })}{!suppliers.length && <div className="empty-state">No supplier names were extracted.</div>}</section></div>}
      {page === "rules" && <div className="page-content"><div className="page-heading"><div><div className="eyebrow">ACCOUNTS PAYABLE</div><h1>Validation rules</h1><p>Rule outcomes currently saved with this dataset.</p></div></div><section className="card simple-list">{[...new Set(invoices.flatMap((invoice) => Object.keys(invoice.checks || {}).filter((key) => typeof invoice.checks?.[key] === "boolean")))].sort().map((key) => { const relevant = invoices.filter((invoice) => typeof invoice.checks?.[key] === "boolean"); const passed = relevant.filter((invoice) => invoice.checks?.[key] === true).length; return <div className="rule-row" key={key}><span className="rule-status"><FileText size={16}/></span><strong>{key.replaceAll("_", " ")}</strong><span>{passed} passed</span><span>{relevant.length - passed} failed</span><small>{relevant.length} invoices checked</small></div> })}</section></div>}
      <footer className="page-footer"><span>Source: {source || "saved invoice results"}</span><span>Elsinore Research AG <i/> Basel, Switzerland</span></footer>
    </main>
  </div>
}

export default App
