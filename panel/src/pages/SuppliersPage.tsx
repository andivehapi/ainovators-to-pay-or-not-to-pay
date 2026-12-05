import { useMemo, useState } from "react"
import { Search } from "lucide-react"
import { formatMoney, initials, isPay, totalsByCurrency } from "../lib/invoices"
import { invoicesRoute, type Route, routeHref } from "../lib/route"
import type { Invoice } from "../types"

export function SuppliersPage({ invoices, loading, onNavigate }: { invoices: Invoice[]; loading: boolean; onNavigate: (route: Route) => void }) {
  const [query, setQuery] = useState("")
  const suppliers = useMemo(() => {
    const groups = new Map<string, Invoice[]>()
    for (const invoice of invoices) {
      const name = invoice.extraction.issuer?.name || "Unknown supplier"
      groups.set(name, [...(groups.get(name) || []), invoice])
    }
    return [...groups.entries()].map(([name, rows]) => ({ name, rows, pay: rows.filter(isPay).length, totals: totalsByCurrency(rows) }))
      .sort((a, b) => b.rows.length - a.rows.length || a.name.localeCompare(b.name))
  }, [invoices])
  const search = query.trim().toLocaleLowerCase()
  const visible = suppliers.filter((supplier) => supplier.name.toLocaleLowerCase().includes(search))
  return <div className="page-content">
    <div className="page-heading"><div>
      <p className="eyebrow">Accounts payable</p><h1>Suppliers</h1>
      <p className="lede">{loading ? "Loading…" : `${suppliers.length} suppliers as named on their invoices. Select one to see its invoices.`}</p>
    </div></div>
    <section className="card table-card">
      <div className="table-toolbar"><label className="search-field"><Search size={17} aria-hidden="true"/><input type="search" aria-label="Search suppliers" placeholder="Search suppliers…" value={query} onChange={(e) => setQuery(e.target.value)}/></label></div>
      <div className="table-scroll">
        <table className="data-table stack-table">
          <thead><tr><th scope="col">Supplier</th><th scope="col" className="num">Invoices</th><th scope="col" className="num">Pay</th><th scope="col" className="num">Don't pay</th><th scope="col" className="num">Invoiced</th></tr></thead>
          <tbody>
            {loading && <tr><td colSpan={5} className="table-message">Loading…</td></tr>}
            {!loading && visible.length === 0 && <tr><td colSpan={5} className="table-message">No supplier matches “{query}”.</td></tr>}
            {!loading && visible.map(({ name, rows, pay, totals }) => {
              const to = invoicesRoute({ query: name })
              return <tr key={name} className="clickable-row" onClick={() => onNavigate(to)}>
                <td><span className="supplier-cell"><span className="avatar" aria-hidden="true">{initials(name)}</span><a className="row-link" href={routeHref(to)} onClick={(e) => { e.preventDefault(); e.stopPropagation(); onNavigate(to) }}>{name}</a></span></td>
                <td className="num" data-label="Invoices">{rows.length}</td>
                <td className="num" data-label="Pay">{pay || <span className="muted">0</span>}</td>
                <td className="num" data-label="Don't pay">{rows.length - pay ? <span className="text-block">{rows.length - pay}</span> : <span className="muted">0</span>}</td>
                <td className="num nowrap span-all" data-label="Invoiced">{totals.map(([code, sum]) => formatMoney(sum, code)).join(", ") || <span className="muted">—</span>}</td>
              </tr>
            })}
          </tbody>
        </table>
      </div>
    </section>
  </div>
}
