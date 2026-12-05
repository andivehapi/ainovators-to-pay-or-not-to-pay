import type { ReactNode } from "react"
import { Check, Minus, QrCode, TriangleAlert, X } from "lucide-react"
import { formatDate, formatMoney, RULE_GROUPS, RULES, ruleStatus, SIGNALS } from "../lib/invoices"
import type { Invoice } from "../types"

/** Passed, failed and not-applicable counts of the 12 rules for one invoice. */
export function ruleCounts(invoice: Invoice) {
  const statuses = RULES.map((rule) => ruleStatus(invoice, rule.reason))
  return {
    passed: statuses.filter((status) => status === "pass").length,
    failed: statuses.filter((status) => status === "fail").length,
    notApplicable: statuses.filter((status) => status === "na").length,
  }
}

/** The 12 decision rules grouped by area, the printed VAT lines, and the signals not used to decide. */
export function RuleList({ invoice }: { invoice: Invoice }) {
  const checks = invoice.checks || {}
  const vatEvidence = Array.isArray(checks.vat_evidence) ? checks.vat_evidence.map(String) : []
  const signals = SIGNALS.filter((signal) => typeof checks[signal.key] === "boolean")
  return <>
    <div className="rule-groups">
      {RULE_GROUPS.map((group) => <div className="rule-group" key={group}>
        <h3>{group}</h3>
        <ul>
          {RULES.filter((rule) => rule.group === group).map((rule) => {
            const status = ruleStatus(invoice, rule.reason)
            const Icon = status === "pass" ? Check : status === "fail" ? X : Minus
            return <li key={rule.reason} className={`rule-line ${status}`}>
              <span className="rule-icon"><Icon size={14} strokeWidth={2.75} aria-hidden="true"/></span>
              <span className="rule-text">{status === "fail" ? rule.failLabel : rule.passLabel}</span>
              <span className="rule-state">{status === "pass" ? "Passed" : status === "fail" ? "Failed" : invoice.error ? "Not checked" : "Not applicable"}</span>
            </li>
          })}
        </ul>
      </div>)}
    </div>
    {vatEvidence.length > 0 && <div className="evidence"><h3>VAT lines printed on the invoice</h3>{vatEvidence.map((line, i) => <code key={`${line}-${i}`}>{line}</code>)}</div>}
    {signals.length > 0 && <details className="signals">
      <summary>Other signals <span className="muted">recorded, not used for the decision</span></summary>
      <ul>{signals.map((signal) => {
        const ok = checks[signal.key] === signal.good
        if (!ok && signal.neutral) return <li key={signal.key} className="rule-line na">
          <span className="rule-icon"><Minus size={14} strokeWidth={2.75} aria-hidden="true"/></span>
          <span className="rule-text">{signal.neutral}</span>
          <span className="rule-state">Differs</span>
        </li>
        return <li key={signal.key} className={`rule-line ${ok ? "pass" : "warn"}`}>
          <span className="rule-icon">{ok ? <Check size={14} strokeWidth={2.75} aria-hidden="true"/> : <X size={14} strokeWidth={2.75} aria-hidden="true"/>}</span>
          <span className="rule-text">{signal.label}</span>
          <span className="rule-state">{ok ? "Yes" : "No"}</span>
        </li>
      })}</ul>
    </details>}
  </>
}

function Field({ label, children, mono = false, note }: { label: string; children?: ReactNode; mono?: boolean; note?: ReactNode }) {
  const empty = children == null || children === false || children === ""
  return <div className="field">
    <dt>{label}</dt>
    <dd className={mono && !empty ? "mono" : ""}>{empty ? <span className="muted">Not found</span> : children}{note}</dd>
  </div>
}

const compact = (value?: string | null) => (value || "").replace(/\s+/g, "").toUpperCase()

function QrNote({ matches }: { matches?: boolean }) {
  if (matches === undefined) return null
  return matches
    ? <span className="field-note"><QrCode size={13} aria-hidden="true"/> Same on the QR-bill</span>
    : <span className="field-note warn"><TriangleAlert size={13} aria-hidden="true"/> Differs from the QR-bill</span>
}

/** The fields Apertus extracted, with the QR-bill's IBAN and total compared where there is one. */
export function ExtractedFields({ invoice }: { invoice: Invoice }) {
  const x = invoice.extraction
  const address = [[x.issuer?.address?.street, x.issuer?.address?.house_number].filter(Boolean).join(" "), [x.issuer?.address?.zip, x.issuer?.address?.city].filter(Boolean).join(" "), x.issuer?.address?.country].filter(Boolean).join(", ")
  const ibanMatches = invoice.qr?.iban && x.payment?.iban ? compact(invoice.qr.iban) === compact(x.payment.iban) : undefined
  const totalMatches = invoice.qr?.total != null && x.total != null ? Math.abs(invoice.qr.total - x.total) < 0.005 : undefined
  return <dl className="fields">
    <Field label="Supplier">{x.issuer?.name}</Field>
    <Field label="Swiss UID" mono>{x.issuer?.uid}</Field>
    <Field label="Address">{address}</Field>
    <Field label="Invoice number" mono>{x.number}</Field>
    <Field label="Issue date">{x.issued_on && formatDate(x.issued_on)}</Field>
    <Field label="Due date">{x.due_on && formatDate(x.due_on)}</Field>
    <Field label="Net amount">{x.subtotal != null && formatMoney(x.subtotal, x.currency)}</Field>
    <Field label="Total" note={<QrNote matches={totalMatches}/>}>{x.total != null && formatMoney(x.total, x.currency)}</Field>
    <Field label="IBAN" mono note={<QrNote matches={ibanMatches}/>}>{x.payment?.iban}</Field>
    <Field label="Payment reference" mono>{x.payment?.reference}</Field>
  </dl>
}
