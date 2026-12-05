import { ArrowRight } from "lucide-react"
import { RULES, ruleStatus } from "../lib/invoices"
import { invoicesRoute, type Route, routeHref } from "../lib/route"
import type { Invoice } from "../types"

export function RulesPage({ invoices, loading, onNavigate }: { invoices: Invoice[]; loading: boolean; onNavigate: (route: Route) => void }) {
  const rows = RULES.map((rule) => {
    const statuses = invoices.map((invoice) => ruleStatus(invoice, rule.reason))
    const refused = statuses.filter((status) => status === "fail").length
    const alone = invoices.filter((invoice) => invoice.reasons?.length === 1 && invoice.reasons[0] === rule.reason).length
    const notApplicable = statuses.filter((status) => status === "na").length
    return { rule, refused, alone, notApplicable }
  })
  const max = Math.max(1, ...rows.map((row) => row.refused))
  return <div className="page-content">
    <div className="page-heading"><div>
      <p className="eyebrow">How decisions are made</p>
      <h1>Decision rules</h1>
      <p className="lede">An invoice is paid only when it passes all 12 rules. They run in code on the fields Apertus extracted, so the same invoice always gets the same answer.</p>
    </div></div>
    <section className="card table-card">
      <div className="table-scroll">
        <table className="data-table rules-table stack-table">
          <thead><tr>
            <th scope="col">Rule</th><th scope="col">Area</th><th scope="col">Invoices refused</th>
            <th scope="col" className="num"><abbr title="Invoices refused by this rule and no other">Only reason</abbr></th>
            <th scope="col" className="num">Not applicable</th><th scope="col"><span className="sr-only">Open</span></th>
          </tr></thead>
          <tbody>
            {loading && <tr><td colSpan={6} className="table-message">Loading…</td></tr>}
            {!loading && rows.map(({ rule, refused, alone, notApplicable }) => {
              const to = invoicesRoute({ status: "not_pay", reason: rule.reason })
              return <tr key={rule.reason} className={refused ? "clickable-row" : ""} onClick={refused ? () => onNavigate(to) : undefined}>
                <td><strong>{rule.passLabel}</strong><small className="cell-sub">Refuses when: {rule.failLabel}</small></td>
                <td className="nowrap" data-label="Area">{rule.group}</td>
                <td className="span-all" data-label="Invoices refused"><span className="bar-cell"><span className="inline-bar" aria-hidden="true"><span style={{ width: `${(refused / max) * 100}%` }}/></span><strong>{refused}</strong></span></td>
                <td className="num" data-label="Only reason">{alone}</td>
                <td className="num muted" data-label="Not applicable">{notApplicable || "—"}</td>
                <td className="num link-cell">{refused > 0 && <a className="icon-link" href={routeHref(to)} onClick={(e) => { e.preventDefault(); e.stopPropagation(); onNavigate(to) }} aria-label={`Show the ${refused} invoices refused by: ${rule.short}`}><ArrowRight size={16}/></a>}</td>
              </tr>
            })}
          </tbody>
        </table>
      </div>
      <footer className="table-footer"><span>Source of truth: <code>src/elsinore/decide.py</code>. “Not applicable” means the rule had nothing to compare, such as a supplier with no IBAN on file.</span></footer>
    </section>
  </div>
}
