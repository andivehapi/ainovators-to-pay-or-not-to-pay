import { useState, type FormEvent } from "react"
import { ArrowRight, BarChart3, Eye, EyeOff, LockKeyhole, ShieldCheck } from "lucide-react"

export type AuthUser = { id: number; name: string; email: string; created_at: string }
export type AuthMode = "login" | "register"

export function AuthPage({ onAuthenticated, initialError = "" }: { onAuthenticated: (user: AuthUser) => void; initialError?: string }) {
  const [mode, setMode] = useState<AuthMode>("login")
  const [name, setName] = useState("")
  const [email, setEmail] = useState("")
  const [password, setPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(initialError)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError("")
    if (mode === "register" && password !== confirmPassword) {
      setError("Your passwords do not match.")
      return
    }
    setBusy(true)
    try {
      const response = await fetch(`/api/auth/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(mode === "register" ? { name, email, password } : { email, password }),
      })
      const result = await response.json() as { user?: AuthUser; error?: string }
      if (!response.ok || !result.user) throw new Error(result.error || "Authentication failed. Try again.")
      onAuthenticated(result.user)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not reach the server. Try again.")
    } finally {
      setBusy(false)
    }
  }

  function changeMode(next: AuthMode) {
    setMode(next); setError(""); setPassword(""); setConfirmPassword("")
  }

  return <main className="auth-screen">
    <section className="auth-aside"><a className="auth-brand" href="#"><span className="brand-mark"><BarChart3 size={20}/></span><span><strong>Elsinore</strong><small>RESEARCH AG · BASEL</small></span></a><div className="auth-aside-copy"><span className="auth-overline">FINANCE WORKSPACE</span><h1>Invoice decisions,<br/>with the details in view.</h1><p>Review extracted invoice data, validate payment details, and keep every decision traceable.</p><div className="auth-assurance"><ShieldCheck size={17}/><span><strong>Private by default</strong><small>Your session is protected and can be revoked at any time.</small></span></div></div><small className="auth-copyright">Elsinore Research AG · Basel, Switzerland</small></section>
    <section className="auth-main"><div className="auth-card"><div className="auth-mobile-brand"><span className="brand-mark"><BarChart3 size={20}/></span><strong>Elsinore</strong></div><div className="auth-heading"><div className="auth-icon"><LockKeyhole size={18}/></div><h2>{mode === "login" ? "Welcome back" : "Create your account"}</h2><p>{mode === "login" ? "Sign in to continue to the invoice workspace." : "Set up your finance reviewer account."}</p></div>
      <form onSubmit={submit} className="auth-form">{mode === "register" && <label>Full name<input autoComplete="name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name"/></label>}<label>Email address<input type="email" autoComplete="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com"/></label><label>Password<span className="password-field"><input type={showPassword ? "text" : "password"} autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={mode === "register" ? 12 : undefined} maxLength={1024} value={password} onChange={(e) => setPassword(e.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Enter your password"}/><button type="button" aria-label={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((value) => !value)}>{showPassword ? <EyeOff size={16}/> : <Eye size={16}/>}</button></span></label>{mode === "register" && <label>Confirm password<input type={showPassword ? "text" : "password"} autoComplete="new-password" required minLength={12} maxLength={1024} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} placeholder="Enter your password again"/></label>}{error && <div className="auth-error" role="alert">{error}</div>}<button className="auth-submit" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}<ArrowRight size={16}/></button></form>
      <div className="auth-switch">{mode === "login" ? <>New to Elsinore? <button onClick={() => changeMode("register")}>Create an account</button></> : <>Already have an account? <button onClick={() => changeMode("login")}>Sign in</button></>}</div><p className="auth-password-note">Passwords must be at least 12 characters and are stored as one-way hashes.</p></div></section>
  </main>
}
