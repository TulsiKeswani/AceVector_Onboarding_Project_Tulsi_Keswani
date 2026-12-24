import { useLocation } from "react-router-dom";

import { useMe } from "./api/hooks";
import { Loaded } from "./components/ui";
import { EmployeeDashboard } from "./pages/EmployeeDashboard";
import { HrDashboard } from "./pages/HrDashboard";
import { LoginPage } from "./pages/LoginPage";
import { ManagerDashboard } from "./pages/ManagerDashboard";
import { WelcomePage } from "./pages/WelcomePage";

const dashboards = { employee: EmployeeDashboard, manager: ManagerDashboard, hr: HrDashboard };

export function App() {
  const { pathname } = useLocation();
  const me = useMe();
  if (pathname === "/welcome") return <WelcomePage />;
  if (me.data === undefined) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-10">
        <Loaded query={me}>{() => null}</Loaded>
      </main>
    );
  }
  if (!me.data) return <LoginPage />;
  const Dashboard = dashboards[me.data.role];
  return <Dashboard me={me.data} />;
}
