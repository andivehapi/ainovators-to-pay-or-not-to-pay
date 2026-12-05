import { reasonLong, reasonShort } from "../lib/invoices"

export function ReasonChip({ reason }: { reason: string }) {
  return <span className="reason-chip" title={reasonLong(reason)}>{reasonShort(reason)}</span>
}

/** Up to `max` reason chips, then a "+n" chip naming the rest. */
export function ReasonChips({ reasons = [], max = 2 }: { reasons?: string[]; max?: number }) {
  if (!reasons.length) return <span className="muted">—</span>
  const rest = reasons.slice(max)
  return <span className="reason-chips">
    {reasons.slice(0, max).map((reason) => <ReasonChip key={reason} reason={reason}/>)}
    {rest.length > 0 && <span className="reason-chip more" title={rest.map(reasonLong).join("\n")}>+{rest.length}</span>}
  </span>
}
