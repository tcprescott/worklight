import type { components } from "../../api-types";
import { ApiError, e, request, show } from "../../http";
import { siteUrl } from "../../lib/native";

type S = components["schemas"];
export type TicketsBoard = S["TicketsBoard"];
export type TicketTypeView = S["TicketTypeView"];
export type PerformanceView = S["PerformanceView"];
export type AccountView = S["AccountView"];
export type FeeTerms = S["FeeTerms"];
export type OrderView = S["OrderView"];
export type OrderList = S["OrderList"];
export type TicketSetupBody = S["TicketSetupBody"];
export type DoorSaleBody = S["DoorSaleBody"];
export type PublicTickets = S["PublicTickets"];
export type PublicOrder = S["PublicOrder"];
export type OrderBody = S["OrderBody"];
export type Placed = S["Placed"];
export type Canceled = S["Canceled"];

const base = (showId: string) => `${show(showId)}/tickets`;
const acct = (theaterId: string) => `/theaters/${e(theaterId)}/tickets/account`;

/** Calls that need no sign-in: the public ticket page and a patron's order link. */
async function open<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(siteUrl(`/api/public${path}`), {
    method,
    headers: body !== undefined ? { "content-type": "application/json" } : {},
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new ApiError(res.status, data.error ?? `Request failed (${res.status})`);
  return data as T;
}

export const ticketsApi = {
  board: (showId: string) => request<TicketsBoard>("GET", base(showId)),
  setup: (showId: string, body: TicketSetupBody) => request<TicketsBoard>("PUT", `${base(showId)}/setup`, body),
  newLink: (showId: string) => request<TicketsBoard>("POST", `${base(showId)}/link`),
  orders: (showId: string, callId: string) => request<OrderList>("GET", `${base(showId)}/performances/${e(callId)}/orders`),
  doorSale: (showId: string, callId: string, body: DoorSaleBody) =>
    request<OrderView>("POST", `${base(showId)}/performances/${e(callId)}/orders`, body),
  cancelPerformance: (showId: string, callId: string) =>
    request<Canceled>("POST", `${base(showId)}/performances/${e(callId)}/cancel`),
  scan: (showId: string, code: string) => request<OrderView>("POST", `${base(showId)}/scan`, { code }),
  admit: (showId: string, orderId: string, count: number) =>
    request<OrderView>("POST", `${base(showId)}/orders/${e(orderId)}/admit`, { count }),
  refund: (showId: string, orderId: string) => request<OrderView>("POST", `${base(showId)}/orders/${e(orderId)}/refund`),

  account: (theaterId: string) => request<AccountView>("GET", acct(theaterId)),
  setFeeIncluded: (theaterId: string, feeIncluded: boolean) =>
    request<AccountView>("PATCH", acct(theaterId), { feeIncluded }),
  connect: (theaterId: string) => request<{ url: string }>("POST", `${acct(theaterId)}/connect`),
  refresh: (theaterId: string) => request<AccountView>("POST", `${acct(theaterId)}/refresh`),
  dashboard: (theaterId: string) => request<{ url: string }>("POST", `${acct(theaterId)}/dashboard`),

  publicPage: (token: string) => open<PublicTickets>("GET", `/tickets/${e(token)}`),
  placeOrder: (token: string, body: OrderBody) => open<Placed>("POST", `/tickets/${e(token)}/orders`, body),
  order: (token: string) => open<PublicOrder>("GET", `/ticket-orders/${e(token)}`),
  cancelOrder: (token: string) => open<PublicOrder>("DELETE", `/ticket-orders/${e(token)}`),
};

/** "$15.00" */
export function money(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

/** The convenience fee the server will charge (the same math as services/tickets.fee_for). */
export function feeFor(lines: { unitCents: number; qty: number }[], fee: FeeTerms): number {
  const subtotal = lines.reduce((s, l) => s + l.unitCents * l.qty, 0);
  if (!subtotal) return 0;
  const paid = lines.reduce((s, l) => s + (l.unitCents > 0 ? l.qty : 0), 0);
  return fee.perTicketCents * paid + Math.floor((subtotal * fee.percentBps) / 10000 + 0.5);
}

/** "$1.00 per ticket + 3%" */
export function feeLabel(fee: FeeTerms): string {
  return `${money(fee.perTicketCents)} per ticket + ${fee.percentBps / 100}%`;
}

/** Dollars typed by staff ("15", "15.50", "$8") to cents; undefined when it isn't a price. */
export function toCents(text: string): number | undefined {
  const t = text.trim().replace(/^\$/, "");
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return undefined;
  return Math.round(parseFloat(t) * 100);
}
