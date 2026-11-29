import { callboardApi } from "./features/callboard/api";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "./api";
import { signOut } from "./auth";
import { featureTabs, STAFF_GROUPS, type StaffGroup, type StaffTab as FeatureTab } from "./features/registry";
import { todayIso } from "./lib/dates";
import { useIsPhone } from "./lib/useMedia";
import { Link, navigate } from "./router";
import { useSession } from "./session";
import type { ShowView } from "./types";
import { Avatar, Icon, Sheet, type IconName } from "./ui";

export function Wordmark(props: { to?: string }) {
  return (
    <Link to={props.to ?? "/"} className="wordmark" aria-label="Places, Please home">
      <img src="/brand/places-please-mark-small.svg" alt="" />
      Places, Please
    </Link>
  );
}

/** Avatar with the account menu: company pages, my conflicts, sign out. */
export function AccountMenu(props: { showId?: string; isStaff?: boolean }) {
  const { me } = useSession();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  const theater = me.theaters[0]?.theater;
  const activeShows = me.shows.filter((s) => s.show.status === "active");
  return (
    <div className="menu" ref={ref}>
      <button className="avatar" aria-label="Account menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Avatar name={me.user.name} email={me.user.email} />
      </button>
      {open && (
        <div className="menu-pop" role="menu">
          <div className="menu-head">
            <div style={{ fontWeight: 700 }}>{me.user.name ?? me.user.email}</div>
            <div className="small muted">{me.user.email}</div>
          </div>
          {theater && <Link to={`/c/${theater.theaterId}`}>Company home</Link>}
          {theater && <Link to={`/c/${theater.theaterId}/staff`}>Staff and admins</Link>}
          {(me.keeps ?? [])
            .filter((k) => k.theaterId !== theater?.theaterId)
            .map((k) => (
              <Link key={k.theaterId} to={`/c/${k.theaterId}/stock`}>
                {me.keeps!.length > 1 ? `${k.theaterName} stock` : "Company stock"}
              </Link>
            ))}
          {activeShows.length > 1 && <Link to="/shows">All my shows</Link>}
          {props.showId && props.isStaff && <Link to={`/shows/${props.showId}/settings`}>Show settings</Link>}
          {props.showId && <Link to={`/shows/${props.showId}/conflicts`}>My conflicts</Link>}
          <Link to="/account">Account and notifications</Link>
          <button
            onClick={() => {
              signOut();
              navigate("/", true);
            }}
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}

/** Top bar for company pages (home, staff, setup). */
export function CompanyShell(props: { context?: string; children: ReactNode }) {
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Wordmark />
          {props.context && <span className="topbar-context">{props.context}</span>}
          <span className="topbar-spacer" />
          <AccountMenu />
        </div>
      </header>
      {props.children}
    </>
  );
}

/** A staff tab's id: one of the core tabs here or a feature's (see src/features). */
export type StaffTab = string;

interface Tab {
  id: StaffTab;
  label: string;
  icon: IconName;
  path: string;
  group: StaffGroup;
}

/** Core tabs, then each feature's, by order. Settings lives in the account menu and the nav. */
export function staffTabs(view: ShowView): Tab[] {
  const core: FeatureTab[] = [
    { id: "schedule", label: "Schedule", icon: "calendar", group: "rehearsals", order: 10 },
    { id: "breakdown", label: "Breakdown", icon: "grid", group: "rehearsals", order: 20 },
    { id: "people", label: "People", icon: "people", group: "company", order: 30 },
  ];
  return [...core, ...featureTabs(view)]
    .sort((a, b) => a.order - b.order)
    .map((t) => ({ id: t.id, label: t.label, icon: t.icon, group: t.group, path: `/shows/${view.show.showId}/${t.id}` }));
}

/** "tech" from the first day of tech (or opening night) until the show is archived; "rehearsal" before. */
export function showPhase(view: ShowView): "rehearsal" | "tech" {
  const from = view.show.techStart ?? view.show.openingDate;
  return view.show.status === "active" && from && todayIso() >= from ? "tech" : "rehearsal";
}

// The four tabs the bar keeps for each phase, in order of preference. If one is switched off or not
// in season, the next one on the list (then any other tab) takes its place.
const PRIMARY: Record<ReturnType<typeof showPhase>, StaffTab[]> = {
  rehearsal: ["schedule", "people", "callboard", "reports", "breakdown"],
  tech: ["attendance", "callboard", "reports", "safety", "schedule", "people"],
};
const PRIMARY_COUNT = 4;

/** Splits the tabs into the ones always on the bar and the rest, which go in More (or group menus). */
export function splitTabs(view: ShowView): { primary: Tab[]; rest: Tab[] } {
  const tabs = staffTabs(view);
  // Five or fewer fit a phone as they are, so there's nothing to tuck away.
  if (tabs.length <= PRIMARY_COUNT + 1) return { primary: tabs, rest: [] };
  const byId = new Map(tabs.map((t) => [t.id, t]));
  const picked = PRIMARY[showPhase(view)].filter((id) => byId.has(id)).slice(0, PRIMARY_COUNT);
  for (const t of tabs) if (picked.length < PRIMARY_COUNT && !picked.includes(t.id)) picked.push(t.id);
  return { primary: picked.map((id) => byId.get(id)!), rest: tabs.filter((t) => !picked.includes(t.id)) };
}

function grouped(tabs: Tab[]) {
  return STAFF_GROUPS.map((g) => ({ ...g, tabs: tabs.filter((t) => t.group === g.id) })).filter((g) => g.tabs.length);
}

/** A closes-on-Escape, closes-on-click-outside popover for the desktop group menus. */
function usePopover() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | FocusEvent) => !ref.current?.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      ref.current?.querySelector<HTMLButtonElement>("button")?.focus();
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("focusin", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("focusin", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return { open, setOpen, ref };
}

function GroupMenu(props: { label: string; tabs: Tab[]; current: StaffTab }) {
  const { open, setOpen, ref } = usePopover();
  const here = props.tabs.find((t) => t.id === props.current);
  return (
    <div className="menu nav-group" ref={ref}>
      <button type="button" className="nav-group-btn" aria-expanded={open} aria-current={here ? "page" : undefined} onClick={() => setOpen(!open)}>
        {props.label}
        <Icon name="chevron" size={14} strokeWidth={2.5} />
      </button>
      {open && (
        <div className="menu-pop nav-group-pop">
          {props.tabs.map((t) => (
            <Link key={t.id} to={t.path} current={t.id === props.current}>
              <Icon name={t.icon} size={18} />
              {t.label}
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

/** Phone: everything that isn't on the bar, by group, plus show settings. */
function MoreSheet(props: { view: ShowView; rest: Tab[]; current: StaffTab; onClose: () => void }) {
  const phase = showPhase(props.view);
  return (
    <Sheet title="More" onClose={props.onClose}>
      <nav className="more-nav" aria-label="More pages">
        {grouped(props.rest).map((g) => (
          <section key={g.id}>
            <h3 className="more-group">{g.label}</h3>
            {g.tabs.map((t) => (
              <Link key={t.id} to={t.path} current={t.id === props.current}>
                <Icon name={t.icon} size={20} />
                {t.label}
              </Link>
            ))}
          </section>
        ))}
        <section>
          <h3 className="more-group">Show</h3>
          <Link to={`/shows/${props.view.show.showId}/settings`} current={props.current === "settings"}>
            <Icon name="gear" size={20} />
            Show settings
          </Link>
        </section>
      </nav>
      <p className="small muted">
        {phase === "tech"
          ? "During tech and performances the bar holds Attendance, Callboard, Reports and Safety."
          : "From the first day of tech, Attendance and Safety move onto the bar."}
      </p>
      <button type="button" className="btn btn-block" onClick={props.onClose}>
        Close
      </button>
    </Sheet>
  );
}

/** Director and staff pages: top nav on web, top bar plus bottom tabs on phone. */
export function StaffShell(props: { view: ShowView; current: StaffTab; children: ReactNode }) {
  const phone = useIsPhone();
  const [more, setMore] = useState(false);
  const { primary, rest } = splitTabs(props.view);
  const inMore = props.current === "settings" || rest.some((t) => t.id === props.current);
  const archived = props.view.show.status === "archived";
  const banner = archived ? (
    <div className="archived-bar">This show is archived. Everything is read-only.</div>
  ) : null;
  if (phone) {
    return (
      <div className="has-tabs">
        <header className="phone-top">
          <Wordmark />
          <span className="topbar-context">{props.view.show.name}</span>
          <AccountMenu showId={props.view.show.showId} isStaff />
        </header>
        {banner}
        {props.children}
        <nav className="tabs" aria-label="Show">
          {primary.map((t) => (
            <Link key={t.id} to={t.path} current={t.id === props.current}>
              <Icon name={t.icon} />
              {t.label}
            </Link>
          ))}
          {rest.length > 0 && (
            <button type="button" aria-haspopup="dialog" aria-expanded={more} aria-current={inMore ? "page" : undefined} onClick={() => setMore(true)}>
              <Icon name="more" />
              More
            </button>
          )}
        </nav>
        {more && <MoreSheet view={props.view} rest={rest} current={props.current} onClose={() => setMore(false)} />}
      </div>
    );
  }
  return (
    <>
      <header className="topbar">
        <div className="topbar-inner">
          <Wordmark />
          <span className="topbar-context">{props.view.show.name}</span>
          <nav className="topnav" aria-label="Show">
            {primary.map((t) => (
              <Link key={t.id} to={t.path} current={t.id === props.current}>
                {t.label}
              </Link>
            ))}
            {grouped(rest).map((g) =>
              g.tabs.length === 1 ? (
                <Link key={g.id} to={g.tabs[0]!.path} current={g.tabs[0]!.id === props.current}>
                  {g.tabs[0]!.label}
                </Link>
              ) : (
                <GroupMenu key={g.id} label={g.label} tabs={g.tabs} current={props.current} />
              ),
            )}
            <Link to={`/shows/${props.view.show.showId}/settings`} current={props.current === "settings"} aria-label="Show settings">
              <Icon name="gear" size={18} />
            </Link>
          </nav>
          <AccountMenu showId={props.view.show.showId} isStaff />
        </div>
      </header>
      {banner}
      {props.children}
    </>
  );
}

export type ActorTab = "calls" | "conflicts" | "show";

/** Actor pages are phone-first: centered at 480px on a laptop, bottom tabs always. */
export function ActorShell(props: { showId: string; current: ActorTab; children: ReactNode; archived?: boolean }) {
  const base = `/shows/${props.showId}`;
  const tabs: { id: ActorTab; label: string; icon: IconName; path: string }[] = [
    { id: "calls", label: "My calls", icon: "clock", path: `${base}/calls` },
    { id: "conflicts", label: "Conflicts", icon: "calendar", path: `${base}/conflicts` },
    { id: "show", label: "Show", icon: "megaphone", path: base },
  ];
  // Unread callboard notices, as a count on the Show tab (the Show page itself lists them).
  const [unread, setUnread] = useState(0);
  const away = props.current !== "show";
  useEffect(() => {
    if (!away) return setUnread(0);
    let live = true;
    callboardApi
      .callboard(props.showId)
      .then((b) => live && setUnread(b.unread))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [props.showId, away]);
  return (
    <div className="phone-page has-tabs">
      {props.archived && <div className="archived-bar">This show is archived. You can still look back at it.</div>}
      {props.children}
      <nav className="tabs" aria-label="Main">
        {tabs.map((t) => (
          <Link key={t.id} to={t.path} current={t.id === props.current}>
            <span className="tab-icon">
              <Icon name={t.icon} />
              {t.id === "show" && unread > 0 && (
                <span className="tab-badge" aria-label={`${unread} new`}>
                  {unread}
                </span>
              )}
            </span>
            {t.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
