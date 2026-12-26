import { Ribbons } from "./components/Art";
import { SkipLink } from "./components/Nav";
import { LangProvider } from "./lib/i18n";
import { RouterProvider, useLocation } from "./lib/router";
import { SessionProvider, storeKey, useSession } from "./lib/session";
import { Auth } from "./pages/Auth";
import { Bridge } from "./pages/Bridge";
import { CirclePage } from "./pages/Circle";
import { Demo } from "./pages/Demo";
import { Landing } from "./pages/Landing";
import { Legal } from "./pages/Legal";
import { Privacy } from "./pages/Privacy";
import { Stories } from "./pages/Stories";
import { Tool } from "./pages/Tool";

function Routes() {
  const { path } = useLocation();
  const { session } = useSession();
  if (!session) return <div className="page boot" aria-busy="true" />; // wait: storage is keyed by account
  switch (path) {
    case "/app":
      // remount when the account changes so one person's graph never shows under another's
      return <Tool key={storeKey(session.signed_in ? session.user_id : undefined)} />;
    case "/stories":
      return <Stories key={storeKey(session.signed_in ? session.user_id : undefined)} />;
    case "/bridge":
      return <Bridge key={storeKey(session.signed_in ? session.user_id : undefined)} />;
    case "/circle":
      return <CirclePage key={session.signed_in ? session.user_id : "guest"} />;
    case "/demo":
      return <Demo />;
    case "/auth":
      return <Auth />;
    case "/privacy":
      return <Privacy />;
    case "/legal/privacy":
      return <Legal doc="privacy" />;
    case "/legal/terms":
      return <Legal doc="terms" />;
    default:
      return <Landing />;
  }
}

export default function App() {
  return (
    <RouterProvider>
      <LangProvider>
        <SessionProvider>
          <SkipLink />
          <Ribbons />
          <Routes />
        </SessionProvider>
      </LangProvider>
    </RouterProvider>
  );
}
