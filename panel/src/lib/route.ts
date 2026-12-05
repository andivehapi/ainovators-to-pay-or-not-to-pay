import { useEffect, useRef, useState } from "react"
import type { StatusFilter } from "./invoices"

/** `open` names the invoice shown in the slide-over panel of a list page. */
export type Route =
  | { page: "overview"; open?: string }
  | { page: "invoices"; status: StatusFilter; reason: string; query: string; open?: string }
  | { page: "invoice"; id: string }
  | { page: "suppliers" }
  | { page: "rules" }
  | { page: "sessions" }

export type Page = Route["page"]
export type Navigate = (route: Route, replace?: boolean, keepScroll?: boolean) => void
type ListRoute = Extract<Route, { page: "overview" | "invoices" }>

export function parseRoute(hash: string): Route {
  const [path, search = ""] = hash.replace(/^#\/?/, "").split("?")
  const [page, id] = path.split("/")
  const params = new URLSearchParams(search)
  const open = params.get("open") || ""
  if (page === "invoice" && id) return { page: "invoice", id: decodeURIComponent(id) }
  if (page === "invoices") {
    const status = params.get("status")
    return {
      page: "invoices",
      status: status === "pay" || status === "not_pay" ? status : "all",
      reason: params.get("reason") || "",
      query: params.get("q") || "",
      open,
    }
  }
  if (page === "suppliers" || page === "rules" || page === "sessions") return { page }
  return { page: "overview", open }
}

export function routeHref(route: Route): string {
  if (route.page === "invoice") return `#/invoice/${encodeURIComponent(route.id)}`
  const params = new URLSearchParams()
  if (route.page === "invoices") {
    if (route.status !== "all") params.set("status", route.status)
    if (route.reason) params.set("reason", route.reason)
    if (route.query) params.set("q", route.query)
  }
  if ((route.page === "invoices" || route.page === "overview") && route.open) params.set("open", route.open)
  const search = params.toString()
  return `#/${route.page}${search ? `?${search}` : ""}`
}

export const invoicesRoute = (filters: Partial<Omit<Extract<Route, { page: "invoices" }>, "page">> = {}): Route => ({
  page: "invoices", status: "all", reason: "", query: "", open: "", ...filters,
})

/** The current route, kept in the URL hash so the browser's back button and deep links work. */
export function useRoute(): [Route, Navigate] {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash))
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener("hashchange", onChange)
    window.addEventListener("popstate", onChange)
    return () => {
      window.removeEventListener("hashchange", onChange)
      window.removeEventListener("popstate", onChange)
    }
  }, [])
  const navigate: Navigate = (next, replace = false, keepScroll = false) => {
    const href = routeHref(next)
    if (replace) window.history.replaceState(null, "", href)
    else if (window.location.hash !== href) window.history.pushState(null, "", href)
    setRoute(parseRoute(href))
    if (!replace && !keepScroll) window.scrollTo({ top: 0 })
  }
  return [route, navigate]
}

/**
 * The slide-over of a list page. Opening it adds one history entry, so the browser's back button
 * closes it; stepping to another invoice replaces that entry; closing goes back to the plain list.
 * Focus returns to the row the panel was opened from.
 */
export function useSlideOver(route: ListRoute, navigate: Navigate) {
  const pushed = useRef(false)
  const openId = route.open || ""
  const open = (id: string) => {
    if (openId) { navigate({ ...route, open: id }, true, true); return }
    pushed.current = true
    navigate({ ...route, open: id }, false, true)
  }
  const close = () => {
    const id = openId
    if (pushed.current) { pushed.current = false; window.history.back() }
    else navigate({ ...route, open: "" }, true, true)
    window.setTimeout(() => document.querySelector<HTMLElement>(`[data-row-id="${CSS.escape(id)}"] .row-link`)?.focus(), 60)
  }
  return { openId, open, close }
}
