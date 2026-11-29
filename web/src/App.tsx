import { useEffect } from "react";
import { api } from "./api";
import { isSignedIn } from "./auth";
import { companyPage, publicPage, showPage } from "./features/registry";
import { Account } from "./pages/Account";
import { GuidedSetup } from "./pages/actor/GuidedSetup";
import { Join } from "./pages/actor/Join";
import { MyCalls } from "./pages/actor/MyCalls";
import { MyConflicts } from "./pages/actor/MyConflicts";
import { ShowHome } from "./pages/actor/ShowHome";
import { AuthCallback } from "./pages/AuthCallback";
import { Connect } from "./pages/Connect";
import { DeleteAccountHelp } from "./pages/DeleteAccountHelp";
import { Breakdown } from "./pages/director/Breakdown";
import { CompanyHome } from "./pages/director/CompanyHome";
import { Features } from "./pages/director/Features";
import { People } from "./pages/director/People";
import { Schedule } from "./pages/director/Schedule";
import { SetupWizard } from "./pages/director/SetupWizard";
import { ShowSettings } from "./pages/director/ShowSettings";
import { Staff } from "./pages/director/Staff";
import { MagicLink } from "./pages/MagicLink";
import { MyShows } from "./pages/MyShows";
import { Privacy } from "./pages/legal/Privacy";
import { Terms } from "./pages/legal/Terms";
import { SignIn } from "./pages/SignIn";
import { canOnShow } from "./roles";
import { match, navigate, useLocation } from "./router";
import { SessionProvider, useSession } from "./session";
import type { ShowView } from "./types";
import { ErrorView, Loading } from "./ui";
import { useAsync } from "./useAsync";

export function App() {
  const { path, search } = useLocation();

  // Public routes: finishing a sign-in, and invite links (which sign you in themselves).
  // Keyed by the link, so a second link opened in the app (which stays on the same page) is used too.
  if (path === "/auth/magic") return <MagicLink key={search} />;
  if (path === "/auth/callback") return <AuthCallback key={search} />;
  const join = match("/join/{token}", path);
  if (join) return <Join token={join.token!} />;
  if (path === "/delete-account") return <DeleteAccountHelp />;
  if (path === "/privacy") return <Privacy />;
  if (path === "/terms") return <Terms />;
  const pub = publicPage(path);
  if (pub) return pub;
  if (!isSignedIn()) {
    const heading = path === "/connect" ? "Sign in to connect an app" : undefined;
    return <SignIn next={path === "/sign-in" ? "/" : path + search} heading={heading} />;
  }
  // An app such as Claude asking to sign in as you: a page of its own, outside the app's shell.
  if (path === "/connect") return <Connect search={search} />;

  return (
    <SessionProvider>
      {({ loading, error }) =>
        error ? <ErrorView message={error} onRetry={() => location.reload()} /> : loading ? <Loading /> : <SignedIn path={path} />
      }
    </SessionProvider>
  );
}

function SignedIn(props: { path: string }) {
  const { path } = props;
  if (path === "/" || path === "/sign-in") return <Home />;
  if (path === "/shows") return <MyShows />;
  if (path === "/account") return <Account />;
  if (path === "/setup") return <SetupWizard />;

  let m = match("/c/{theaterId}", path);
  if (m) return <CompanyHome theaterId={m.theaterId!} />;
  m = match("/c/{theaterId}/staff", path);
  if (m) return <Staff theaterId={m.theaterId!} />;
  m = match("/c/{theaterId}/new-show", path);
  if (m) return <SetupWizard theaterId={m.theaterId!} />;
  m = match("/c/{theaterId}/features", path);
  if (m) return <Features theaterId={m.theaterId!} />;
  m = match("/c/{theaterId}/{page}", path);
  if (m) return <CompanyFeaturePage theaterId={m.theaterId!} page={m.page!} />;

  m = match("/shows/{showId}/{page}", path) ?? match("/shows/{showId}/{page}/{sub}", path) ?? match("/shows/{showId}", path);
  if (m) return <ShowRoute key={m.showId} showId={m.showId!} page={m.page ?? ""} sub={m.sub} />;

  return <ErrorView message="That page doesn't exist." />;
}

/** "/" sends people where they work: company home for admins, their show for everyone else. */
function Home() {
  const { me } = useSession();
  useEffect(() => {
    const theater = me.theaters[0];
    const active = me.shows.filter((s) => s.show.status === "active");
    if (theater) navigate(`/c/${theater.theater.theaterId}`, true);
    // A keeper who isn't on any show works from the company stock.
    else if (active.length === 0 && me.keeps?.[0]) navigate(`/c/${me.keeps[0].theaterId}/stock`, true);
    else if (active.length === 1) navigate(`/shows/${active[0]!.show.showId}`, true);
    else navigate("/shows", true);
  }, [me]);
  return <Loading />;
}

export interface ShowPageProps {
  view: ShowView;
  reloadView: () => Promise<void>;
  sub?: string;
}

function ShowRoute(props: { showId: string; page: string; sub?: string }) {
  const { data: view, error, reload } = useAsync(() => api.show(props.showId), [props.showId]);
  if (error) return <ErrorView message={error} />;
  if (!view) return <Loading />;
  const pageProps: ShowPageProps = { view, reloadView: async () => void (await reload()), sub: props.sub };
  const staff = canOnShow(view.role, "schedule:edit");

  switch (props.page) {
    case "":
      // Staff land on their working page; cast and crew land on the show page.
      if (staff) {
        navigate(`/shows/${props.showId}/schedule`, true);
        return <Loading />;
      }
      return <ShowHome {...pageProps} />;
    case "setup":
      return <GuidedSetup {...pageProps} />;
    case "conflicts":
      return <MyConflicts {...pageProps} />;
    case "calls":
      return <MyCalls {...pageProps} />;
    case "schedule":
      return staff ? <Schedule {...pageProps} /> : <NotForYou />;
    case "breakdown":
      return staff ? <Breakdown {...pageProps} /> : <NotForYou />;
    case "people":
      return staff ? <People {...pageProps} /> : <NotForYou />;
    case "settings":
      return staff ? <ShowSettings {...pageProps} /> : <NotForYou />;
    default: {
      // Everything else belongs to a feature (src/features/<name>).
      const found = showPage(props.page, view.features);
      if (!found) return <ErrorView message="That page doesn't exist." />;
      if (!found.on) return <SwitchedOff />;
      const allowed = found.page.allowed ? found.page.allowed(view, staff) : staff;
      return allowed ? found.page.render(pageProps) : <NotForYou />;
    }
  }
}

/** A company page that belongs to a feature, while the company has that feature switched on. */
function CompanyFeaturePage(props: { theaterId: string; page: string }) {
  const { me } = useSession();
  // Admins know the company's switches; a keeper on the stock page is checked by the server.
  const enabled = me.theaters.find((t) => t.theater.theaterId === props.theaterId)?.features;
  const found = companyPage(props.page, enabled);
  if (!found) return <ErrorView message="That page doesn't exist." />;
  if (!found.on) return <SwitchedOff />;
  return <>{found.page.render(props.theaterId)}</>;
}

function SwitchedOff() {
  return <ErrorView message="This company has switched that feature off. A company admin can turn it on under Features on company home." />;
}

function NotForYou() {
  return <ErrorView message="Only show staff can open this page." />;
}
