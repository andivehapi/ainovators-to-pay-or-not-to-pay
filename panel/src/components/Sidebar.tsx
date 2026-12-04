import { BarChart3, FileText, ShieldCheck, Users } from "lucide-react"

export type Page = "overview" | "invoices" | "review" | "detail" | "suppliers" | "rules"
const items: { id: Page; label: string; Icon: typeof FileText }[] = [
  { id: "overview", label: "Overview", Icon: BarChart3 },
  { id: "invoices", label: "Invoices", Icon: FileText },
  { id: "review", label: "Review queue", Icon: ShieldCheck },
  { id: "suppliers", label: "Suppliers", Icon: Users },
  { id: "rules", label: "Validation rules", Icon: ShieldCheck },
]

export function Sidebar({ page, onNavigate, reviewCount }: { page: Page; onNavigate: (page: Page) => void; reviewCount: number }) {
  return <aside className="sidebar">
    <a className="brand-lockup" href="#overview" onClick={(e) => { e.preventDefault(); onNavigate("overview") }}>
      <span className="brand-mark"><BarChart3 size={19} strokeWidth={2.5} /></span>
      <span><strong className="brand-name">Elsinore</strong><small className="brand-caption">RESEARCH AG · BASEL</small></span>
    </a>
    <div className="nav-section-label">WORKSPACE</div>
    <nav className="side-nav" aria-label="Primary navigation">{items.map(({ id, label, Icon }) => <button key={id} className={`nav-item ${page === id ? "active" : ""}`} onClick={() => onNavigate(id)}><Icon size={17} /><span>{label}</span>{id === "review" && reviewCount > 0 && <span className="nav-count">{reviewCount}</span>}</button>)}</nav>
    <div className="sidebar-bottom"><div className="sidebar-note"><ShieldCheck size={16} /><div><strong>Decision support</strong><small>Rule based and reviewable</small></div></div><div className="user-profile"><div className="user-avatar">EG</div><div className="user-copy"><strong>Edin G.</strong><small>Finance reviewer</small></div></div></div>
  </aside>
}
