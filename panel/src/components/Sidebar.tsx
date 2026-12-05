import { type MouseEvent, useEffect, useRef } from "react"
import { FileText, LayoutDashboard, ListChecks, LogOut, OctagonX, ShieldCheck, Users } from "lucide-react"
import { initials } from "../lib/invoices"
import { invoicesRoute, type Route, routeHref } from "../lib/route"
import type { AuthUser } from "../pages/AuthPage"
import { BrandMark } from "./BrandMark"

type Item = { label: string; Icon: typeof FileText; to: Route; active: (route: Route) => boolean; count?: number | null }

export function Sidebar({ route, onNavigate, blockedCount, user, onLogout }: { route: Route; onNavigate: (route: Route) => void; blockedCount: number | null; user: AuthUser; onLogout: () => void }) {
  const items: Item[] = [
    { label: "Overview", Icon: LayoutDashboard, to: { page: "overview" }, active: (r) => r.page === "overview" },
    { label: "All invoices", Icon: FileText, to: invoicesRoute(), active: (r) => (r.page === "invoices" && r.status !== "not_pay") || r.page === "invoice" },
    { label: "Don't pay", Icon: OctagonX, to: invoicesRoute({ status: "not_pay" }), active: (r) => r.page === "invoices" && r.status === "not_pay", count: blockedCount },
    { label: "Suppliers", Icon: Users, to: { page: "suppliers" }, active: (r) => r.page === "suppliers" },
    { label: "Decision rules", Icon: ListChecks, to: { page: "rules" }, active: (r) => r.page === "rules" },
  ]
  // On narrow screens the sections scroll sideways: keep the current one in view (again once the
  // web fonts have loaded and the counts have arrived, since both change the strip's width).
  const nav = useRef<HTMLElement>(null)
  const currentLabel = items.find((item) => item.active(route))?.label
  useEffect(() => {
    const reveal = () => {
      const strip = nav.current
      const current = strip?.querySelector<HTMLElement>("[aria-current=page]")
      if (!strip || !current || strip.scrollWidth <= strip.clientWidth) return
      const box = strip.getBoundingClientRect()
      const item = current.getBoundingClientRect()
      if (item.left < box.left || item.right > box.right) strip.scrollLeft += item.left + item.width / 2 - (box.left + box.width / 2)
    }
    reveal()
    void document.fonts.ready.then(reveal)
  }, [currentLabel, blockedCount])
  const link = (to: Route) => ({ href: routeHref(to), onClick: (e: MouseEvent) => { e.preventDefault(); onNavigate(to) } })
  return <aside className="sidebar">
    <a className="brand-lockup" {...link({ page: "overview" })}>
      <BrandMark/>
      <span><strong className="brand-name">Elsinore</strong><small className="brand-caption">Invoice desk</small></span>
    </a>
    <nav ref={nav} className="side-nav" aria-label="Primary">
      {items.map(({ label, Icon, to, active, count }) => {
        const current = active(route)
        return <a key={label} className={`nav-item ${current ? "active" : ""}`} aria-current={current ? "page" : undefined} {...link(to)}>
          <Icon size={18} aria-hidden="true"/><span>{label}</span>
          {count != null && count > 0 && <span className="nav-count" aria-label={`${count} invoices`}>{count}</span>}
        </a>
      })}
    </nav>
    <div className="sidebar-bottom">
      <div className="sidebar-note"><ShieldCheck size={18} aria-hidden="true"/><p><strong>Every decision has a reason</strong>Rules are deterministic; the model only reads the invoice.</p></div>
      <div className="user-profile">
        <span className="user-avatar" aria-hidden="true">{initials(user.name)}</span>
        <span className="user-copy"><strong>{user.name}</strong><small>{user.email}</small></span>
      </div>
      <div className="account-actions">
        <a className={`account-action ${route.page === "sessions" ? "active" : ""}`} title="Sessions" aria-current={route.page === "sessions" ? "page" : undefined} {...link({ page: "sessions" })}><ShieldCheck size={16} aria-hidden="true"/><span className="account-label">Sessions</span></a>
        <button className="account-action" onClick={onLogout} title="Sign out"><LogOut size={16} aria-hidden="true"/><span className="account-label">Sign out</span></button>
      </div>
    </div>
  </aside>
}
