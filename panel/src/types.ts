export type Address = { street?: string | null; house_number?: string | null; zip?: string | null; city?: string | null }
export type Invoice = {
  id: string
  kind?: string
  pages?: number
  error?: string | null
  disposition: "pay" | "not_pay" | string
  reasons?: string[]
  checks?: Record<string, unknown>
  extraction: {
    number?: string | null
    issued_on?: string | null
    due_on?: string | null
    currency?: string | null
    subtotal?: number | null
    total?: number | null
    issuer?: { name?: string | null; uid?: string | null; address?: Address | null } | null
    payment?: { iban?: string | null; reference?: string | null } | null
    [key: string]: unknown
  }
}
export type InvoiceResponse = { split: "train" | "test"; source: string; invoices: Invoice[] }
export type FieldEvidence = { label: string; printed_date?: string; printed_value?: string; value?: number }
export type InvoiceRecovery = {
  extraction: Invoice["extraction"]
  checks: Invoice["checks"]
  disposition: Invoice["disposition"]
  reasons: string[]
  evidence: Record<string, FieldEvidence>
}
