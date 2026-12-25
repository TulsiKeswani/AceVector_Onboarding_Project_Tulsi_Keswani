import { useLocation } from "react-router-dom";

import { useMe } from "./api/hooks";
import { Loaded } from "./components/ui";
import { EmployeeDashboard } from "./pages/EmployeeDashboard";
import { HrDashboard } from "./pages/HrDashboard";
import { LandingPage } from "./pages/LandingPage";
import { ManagerDashboard } from "./pages/ManagerDashboard";
import { SignInPage } from "./pages/SignInPage";
import { WelcomePage } from "./pages/WelcomePage";

const dashboards = { employee: EmployeeDashboard, manager: ManagerDashboard, hr: HrDashboard };

export function App() {
  const { pathname, search } = useLocation();
  const me = useMe();
  if (pathname === "/welcome") return <WelcomePage />;
  if (!me.data) {
    // These do not wait for the API, which can take a minute to wake up.
    if (pathname === "/" && !search) return <LandingPage />;
    if (pathname.startsWith("/sign-in")) return <SignInPage />;
  }
  if (me.data === undefined) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-10">
        <Loaded query={me}>{() => null}</Loaded>
      </main>
    );
  }
  if (!me.data) return <SignInPage />;
  const Dashboard = dashboards[me.data.role];
  return <Dashboard me={me.data} />;
}
