import { useCallback, useEffect, useState } from "react"
import { Clock3, Monitor, ShieldCheck, Smartphone, Trash2 } from "lucide-react"

export type SessionInfo = { id: number; user_agent: string; created_at: string; last_seen_at: string; expires_at: string; current: boolean }
function dateTime(value: string) { const date = new Date(value); return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date) }
function deviceLabel(ua: string) { if (/iphone|android|mobile/i.test(ua)) return "Mobile browser"; if (/ipad|tablet/i.test(ua)) return "Tablet browser"; if (/firefox/i.test(ua)) return "Firefox browser"; if (/edg/i.test(ua)) return "Edge browser"; if (/chrome|chromium/i.test(ua)) return "Chrome browser"; if (/safari/i.test(ua)) return "Safari browser"; return ua ? "Web browser" : "Browser session" }

export function SessionsPage({ onExpired }: { onExpired: () => void }) {
  const [sessions, setSessions] = useState<SessionInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [message, setMessage] = useState("")
  const load = useCallback(async () => {
    setLoading(true); setError("")
    try {
      const response = await fetch("/api/auth/sessions")
      if (response.status === 401) { onExpired(); return }
      const result = await response.json() as { sessions?: SessionInfo[]; error?: string }
      if (!response.ok) throw new Error(result.error || "Could not load sessions.")
      setSessions(result.sessions || [])
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not load sessions.") }
    finally { setLoading(false) }
  }, [onExpired])
  useEffect(() => { void load() }, [load])

  async function revoke(url: string, body?: object) {
    setBusy(true); setError(""); setMessage("")
    try {
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) })
      const result = await response.json() as { error?: string; revoked?: number }
      if (response.status === 401) { onExpired(); return }
      if (!response.ok) throw new Error(result.error || "Could not revoke that session.")
      setMessage(typeof result.revoked === "number" ? `${result.revoked} other session${result.revoked === 1 ? "" : "s"} signed out.` : "Session signed out.")
      await load()
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Could not update sessions.") }
    finally { setBusy(false) }
  }

  const otherCount = sessions.filter((item) => !item.current).length
  return <div className="page-content"><div className="page-heading"><div><div className="eyebrow">ACCOUNT SECURITY</div><h1>Active sessions</h1><p>Review signed-in browsers and end sessions you no longer recognize.</p></div>{otherCount > 0 && <button className="button button-secondary" disabled={busy} onClick={() => void revoke("/api/auth/sessions/revoke-others")}>Sign out other sessions</button>}</div>
    <section className="card sessions-card"><div className="sessions-intro"><span className="sessions-shield"><ShieldCheck size={18}/></span><div><strong>Sessions for this account</strong><p>Sessions expire after 30 days. Signing out revokes access on the server immediately.</p></div></div>{error && <div className="session-alert" role="alert">{error}</div>}{message && <div className="session-success" role="status">{message}</div>}{loading ? <div className="session-empty">Loading active sessions…</div> : sessions.map((session) => { const Icon = /mobile|android|iphone|ipad/i.test(session.user_agent) ? Smartphone : Monitor; return <article className="session-row" key={session.id}><span className="session-device"><Icon size={18}/></span><div className="session-info"><strong>{deviceLabel(session.user_agent)}{session.current && <em>Current session</em>}</strong><span>Last active {dateTime(session.last_seen_at)}</span><small>Signed in {dateTime(session.created_at)} · Expires {dateTime(session.expires_at)}</small></div>{!session.current && <button className="revoke-session" disabled={busy} onClick={() => void revoke(`/api/auth/sessions/${session.id}/revoke`)}><Trash2 size={14}/><span>Revoke</span></button>}</article> })}{!loading && sessions.length === 0 && <div className="session-empty">No active sessions were found.</div>}<footer className="sessions-footer"><Clock3 size={14}/> Session tokens are stored in an HTTP-only cookie.</footer></section>
  </div>
}
