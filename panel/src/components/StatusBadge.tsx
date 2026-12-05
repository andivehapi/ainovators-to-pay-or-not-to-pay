import { CircleAlert, CircleCheck, OctagonX } from "lucide-react"
import { isPay } from "../lib/invoices"
import type { Invoice } from "../types"

/** Pay / Don't pay, always with an icon and text so the colour is never the only cue. */
export function StatusBadge({ invoice, size = "md" }: { invoice: Invoice; size?: "md" | "lg" }) {
  const iconSize = size === "lg" ? 18 : 14
  if (invoice.error) return <span className={`status-badge status-error ${size}`}><CircleAlert size={iconSize} aria-hidden="true"/>Error</span>
  return isPay(invoice)
    ? <span className={`status-badge status-pay ${size}`}><CircleCheck size={iconSize} aria-hidden="true"/>Pay</span>
    : <span className={`status-badge status-block ${size}`}><OctagonX size={iconSize} aria-hidden="true"/>Don't pay</span>
}
