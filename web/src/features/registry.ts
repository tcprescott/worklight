/**
 * Features plug into the app from their own folder: src/features/<name>/index.tsx default-exports a
 * Feature, and this file collects them all with import.meta.glob. A new feature adds a folder and edits
 * nothing shared (no route switch, tab list or card list to append to).
 */
import { createElement, Fragment, type ReactNode } from "react";
import type { ShowPageProps } from "../App";
import { match } from "../router";
import type { ShowView } from "../types";
import type { IconName } from "../ui";

export interface ShowPage {
  /** The /shows/{showId}/{page} segment(s) this page answers to. */
  page: string | string[];
  /** Who may open it. Leave out for staff only. */
  allowed?: (view: ShowView, staff: boolean) => boolean;
  render: (props: ShowPageProps) => ReactNode;
}

export interface StaffTab {
  /** Also the page segment, and what StaffShell's `current` names. */
  id: string;
  label: string;
  icon: IconName;
  /** Position among the tabs: Schedule 10, Breakdown 20, People 30; features fill in around them. */
  order: number;
  visible?: (view: ShowView) => boolean;
}

export interface CompanyPage {
  /** The segment after /c/{theaterId}/, e.g. "stock". */
  page: string;
  render: (theaterId: string) => ReactNode;
}

/** A card or panel placed among the page's own sections, by order (see each page for its numbers). */
export interface Slot<P> {
  order: number;
  render: (props: P) => ReactNode;
}

/** A page anyone can open without signing in, such as a public sign-up form. */
export interface PublicPage {
  /** A router pattern, e.g. "/audition/{token}". */
  path: string;
  render: (params: Record<string, string | undefined>) => ReactNode;
}

export interface Feature {
  /** Pages outside sign-in, matched before anything else. */
  publicPages?: PublicPage[];
  showPages?: ShowPage[];
  staffTabs?: StaffTab[];
  companyPages?: CompanyPage[];
  /** Panels on company home's side column. */
  companyPanels?: Slot<{ theaterId: string }>[];
  /** Cards on the Account page. */
  accountCards?: Slot<{ onSaved: (message: string) => void }>[];
  /** Sections on an actor's show home. */
  showHome?: Slot<{ view: ShowView }>[];
  /** Cards above the list on My calls. */
  myCalls?: Slot<{ showId: string; userId: string }>[];
}

const modules = import.meta.glob<{ default: Feature }>("./*/index.tsx", { eager: true });
export const features: Feature[] = Object.keys(modules)
  .sort()
  .map((k) => modules[k]!.default);

export function showPage(page: string): ShowPage | undefined {
  for (const f of features)
    for (const p of f.showPages ?? []) if (p.page === page || (Array.isArray(p.page) && p.page.includes(page))) return p;
  return undefined;
}

export function publicPage(path: string): ReactNode | undefined {
  for (const f of features)
    for (const p of f.publicPages ?? []) {
      const m = match(p.path, path);
      if (m) return p.render(m);
    }
  return undefined;
}

export function companyPage(page: string): CompanyPage | undefined {
  return features.flatMap((f) => f.companyPages ?? []).find((p) => p.page === page);
}

export function featureTabs(view: ShowView): StaffTab[] {
  return features.flatMap((f) => f.staffTabs ?? []).filter((t) => !t.visible || t.visible(view));
}

type SlotName = "companyPanels" | "accountCards" | "showHome" | "myCalls";
type SlotProps<K extends SlotName> = NonNullable<Feature[K]>[number] extends Slot<infer P> ? P : never;

/**
 * Lays out a page's own sections and its features' sections together, by order. Pass the page's own
 * as [order, node] pairs.
 */
export function withSlots<K extends SlotName>(name: K, props: SlotProps<K>, own: [number, ReactNode][]): ReactNode[] {
  const theirs = features.flatMap((f) => (f[name] ?? []) as Slot<SlotProps<K>>[]).map((s) => [s.order, s.render(props)] as [number, ReactNode]);
  return [...own, ...theirs]
    .sort((a, b) => a[0] - b[0])
    .map(([, node], i) => createElement(Fragment, { key: i }, node));
}
