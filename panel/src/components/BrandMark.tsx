import { FileCheck2 } from "lucide-react"

export function BrandMark({ size = 32 }: { size?: number }) {
  return <span className="brand-mark" style={{ width: size, height: size }} aria-hidden="true"><FileCheck2 size={Math.round(size * 0.56)} strokeWidth={2.2}/></span>
}
