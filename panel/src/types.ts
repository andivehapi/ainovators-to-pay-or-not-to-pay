export type Invoice = {
  id: string
  kind?: string
  pages?: number
  raw?: Record<string, unknown>
  extraction: {
    number?: string | null
    issued_on?: string | null
    due_on?: string | null
    currency?: string | null
    issuer?: {
      name?: string | null
      uid?: string | null
      address?: Record<string, string | null>
    }
    subtotal?: number | null
    total?: number | null
    payment?: { iban?: string | null; reference?: string | null }
  }
  checks?: Record<string, boolean | number | string | null | unknown[]>
  disposition: "pay" | "not_pay"
  reasons?: string[]
  error?: string
}

export type InvoiceResponse = {
  split: "train" | "test"
  source: string
  invoices: Invoice[]
}
