import { useCallback, useEffect, useMemo, useState } from "react"
import { AlertCircle, FolderOpen, RefreshCw } from "lucide-react"
import { BrandMark } from "./components/BrandMark"
import { Sidebar } from "./components/Sidebar"
import { isPay } from "./lib/invoices"
import { invoicesRoute, type Route, routeHref, useRoute } from "./lib/route"
import { AuthPage, type AuthUser } from "./pages/AuthPage"
import { InvoiceReviewPage } from "./pages/InvoiceReviewPage"
import { InvoicesPage } from "./pages/InvoicesPage"
import { OverviewPage } from "./pages/OverviewPage"
import { RulesPage } from "./pages/RulesPage"
import { SessionsPage } from "./pages/SessionsPage"
import { SuppliersPage } from "./pages/SuppliersPage"
import type { Invoice, InvoiceResponse, Split } from "./types"

const TITLES: Record<Route["page"], string> = {
  overview: "Overview", invoices: "Invoices", invoice: "Invoice", suppliers: "Suppliers", rules: "Decision rules", sessions: "Sessions & security",
}
const SPLIT_KEY = "elsinore.split"

function App() {
  const [route, navigate] = useRoute()
  const [split, setSplit] = useState<Split>(() => (localStorage.getItem(SPLIT_KEY) === "train" ? "train" : "test"))
  const [user, setUser] = useState<AuthUser | null>(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authError, setAuthError] = useState("")
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [reloadVersion, setReloadVersion] = useState(0)
  // The invoices of the last list the reviewer looked at, in its order: "Next" walks through it.
  const [listIds, setListIds] = useState<string[]>([])
  const [lastList, setLastList] = useState<Route>(invoicesRoute())
  useEffect(() => { if (route.page === "invoices") setLastList(route) }, [route])

  useEffect(() => {
    const controller = new AbortController()
    fetch("/api/auth/session", { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error("Could not check your sign-in session.")
        return response.json() as Promise<{ user: AuthUser | null }>
      })
      .then((result) => setUser(result.user))
      .catch((reason: Error) => { if (reason.name !== "AbortError") setAuthError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setAuthLoading(false) })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!user) { setInvoices([]); setLoading(false); return }
    const controller = new AbortController()
    setLoading(true); setError("")
    fetch(`/api/invoices?split=${split}`, { signal: controller.signal })
      .then(async (response) => {
        if (response.status === 401) { setUser(null); throw new Error("Your session expired. Sign in again.") }
        if (!response.ok) throw new Error(`Could not load invoices (${response.status}).`)
        return response.json() as Promise<InvoiceResponse>
      })
      .then((data) => setInvoices(data.invoices))
      .catch((reason: Error) => { if (reason.name !== "AbortError") setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [split, reloadVersion, user])

  const chooseSplit = (next: Split) => { localStorage.setItem(SPLIT_KEY, next); setSplit(next); setListIds([]) }
  const handleSessionExpired = useCallback(() => setUser(null), [])
  const blockedCount = useMemo(() => invoices.filter((invoice) => !isPay(invoice)).length, [invoices])

  async function signOut() {
    setAuthError("")
    try {
      const response = await fetch("/api/auth/logout", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
      if (!response.ok) throw new Error("Could not sign out. Please try again.")
      setUser(null); setInvoices([]); navigate({ page: "overview" }, true)
    } catch (reason) { setAuthError(reason instanceof Error ? reason.message : "Could not sign out. Please try again.") }
  }

  if (authLoading) return <main className="splash"><BrandMark size={36}/><span>Opening the invoice desk…</span></main>
  if (!user) return <AuthPage initialError={authError} onAuthenticated={(account) => { setAuthError(""); setUser(account) }}/>

  const selected = route.page === "invoice" ? invoices.find((invoice) => invoice.id === route.id) : undefined
  // A fresh clone has no saved results until the pipeline has run: say so instead of showing zeros.
  const noResults = !loading && !error && invoices.length === 0 && route.page !== "sessions"
  const steppingIds = selected && listIds.includes(selected.id) ? listIds : invoices.map((invoice) => invoice.id)

  return <div className="app-shell">
    <a className="skip-link" href="#main">Skip to content</a>
    <Sidebar route={route} onNavigate={navigate} blockedCount={loading ? null : blockedCount} user={user} onLogout={() => void signOut()}/>
    <div className="workspace">
      <header className="topbar">
        <nav className="breadcrumbs" aria-label="Breadcrumb">
          <span>Invoice desk</span><span aria-hidden="true">/</span>
          {route.page === "invoice"
            ? <><a href={routeHref(lastList)} onClick={(e) => { e.preventDefault(); navigate(lastList) }}>Invoices</a><span aria-hidden="true">/</span><strong className="mono">{route.id}</strong></>
            : <strong>{TITLES[route.page]}</strong>}
        </nav>
        <div className="dataset-switch" role="radiogroup" aria-label="Dataset">
          <span className="dataset-label">Dataset</span>
          {(["test", "train"] as const).map((value) => <button key={value} role="radio" aria-checked={split === value} className={split === value ? "active" : ""} onClick={() => chooseSplit(value)}>{value === "test" ? "Test" : "Training"}<span>{value === split && !loading ? invoices.length : value === "test" ? 200 : 400}</span></button>)}
        </div>
      </header>
      {(error || authError) && <div className="global-error" role="alert"><AlertCircle size={18} aria-hidden="true"/><span>{error || authError}</span>{error && <button className="button button-secondary button-sm" onClick={() => setReloadVersion((value) => value + 1)}><RefreshCw size={14} aria-hidden="true"/> Retry</button>}</div>}
      <main id="main" tabIndex={-1}>
        {noResults && <div className="page-content"><section className="card no-results">
          <span className="no-results-icon" aria-hidden="true"><FolderOpen size={22}/></span>
          <h1>No saved decisions for the {split === "test" ? "test" : "training"} set yet</h1>
          <p>The panel shows what the pipeline wrote to <code>cache/results/{split}.jsonl</code>. Run the pipeline once, then reload.</p>
          <pre><code>{split === "test" ? "make run-test" : "make run-train"}</code></pre>
          <button className="button button-primary" onClick={() => setReloadVersion((value) => value + 1)}><RefreshCw size={16} aria-hidden="true"/> Reload</button>
        </section></div>}
        {!noResults && <>
        {route.page === "overview" && <OverviewPage invoices={invoices} loading={loading} split={split} route={route} onNavigate={navigate}/>}
        {route.page === "invoices" && <InvoicesPage invoices={invoices} loading={loading} split={split} route={route} onNavigate={navigate} onListChange={setListIds}/>}
        {route.page === "invoice" && <InvoiceReviewPage invoice={selected} loading={loading} split={split} ids={steppingIds} backTo={lastList} onNavigate={navigate}/>}
        {route.page === "suppliers" && <SuppliersPage invoices={invoices} loading={loading} onNavigate={navigate}/>}
        {route.page === "rules" && <RulesPage invoices={invoices} loading={loading} onNavigate={navigate}/>}
        </>}
        {route.page === "sessions" && <SessionsPage onExpired={handleSessionExpired}/>}
      </main>
      <footer className="page-footer"><span>Elsinore Research AG, Basel</span></footer>
    </div>
  </div>
}

export default App
