import { CircleAlert, CircleCheck } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { invoiceStatus } from "../lib/invoices"
import type { Invoice } from "../types"

export function StatusBadge({ invoice }: { invoice: Invoice }) {
  const failed = Boolean(invoice.error)
  const hold = invoice.disposition === "not_pay"
  const Icon = failed || hold ? CircleAlert : CircleCheck
  return <Badge className={`status-badge ${failed ? "status-error" : hold ? "status-hold" : "status-ready"}`}><Icon size={13} />{invoiceStatus(invoice)}</Badge>
}
