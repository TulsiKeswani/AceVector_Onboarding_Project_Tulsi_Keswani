import { useMe } from "./api/hooks";
import { Loaded } from "./components/ui";
import { EmployeeDashboard } from "./pages/EmployeeDashboard";
import { LoginPage } from "./pages/LoginPage";

export function App() {
  const me = useMe();
  if (me.data === undefined) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-10">
        <Loaded query={me}>{() => null}</Loaded>
      </main>
    );
  }
  return me.data ? <EmployeeDashboard me={me.data} /> : <LoginPage />;
}
