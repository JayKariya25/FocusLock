import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";
import { useSession } from "./auth/useSession";
import { Layout } from "./components/Layout";
import { ContactsPage } from "./pages/Contacts";
import { DevicesPage } from "./pages/Devices";
import { EmergencyPage } from "./pages/Emergency";
import { LoginPage } from "./pages/Login";
import { RulesPage } from "./pages/Rules";
import { SettingsPage } from "./pages/Settings";
import { TodayPage } from "./pages/Today";
import { Loading } from "./components/ui";

// The report brings in the chart library (~400 kB); load it only when the tab is opened.
const ReportPage = lazy(() => import("./pages/Report").then((m) => ({ default: m.ReportPage })));

function RequireAuth({ children }: { children: React.ReactNode }) {
  const session = useSession();
  const location = useLocation();
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<TodayPage />} />
        <Route path="emergency" element={<EmergencyPage />} />
        <Route path="rules" element={<RulesPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="devices" element={<DevicesPage />} />
        <Route path="report" element={<Suspense fallback={<Loading />}><ReportPage /></Suspense>} />
        <Route path="history" element={<Navigate to="/report" replace />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
