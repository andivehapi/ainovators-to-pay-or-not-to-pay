export type Address = { street?: string | null; house_number?: string | null; zip?: string | null; city?: string | null; country?: string | null }
export type Split = "train" | "test"
export type Invoice = {
  id: string
  /** "text" for a PDF with a text layer, "ocr" for a scan. */
  kind?: string
  pages?: number
  error?: string | null
  disposition: "pay" | "not_pay" | string
  reasons?: string[]
  checks?: Record<string, unknown>
  /** The Swiss QR-bill payment part, when one was found. */
  qr?: { iban?: string | null; total?: number | null; currency?: string | null; reference?: string | null } | null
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
export type InvoiceResponse = { split: Split; source: string; invoices: Invoice[] }
