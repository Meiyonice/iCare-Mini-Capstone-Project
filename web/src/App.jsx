import { Navigate, Route, Routes } from 'react-router-dom';

import { AuthProvider, useAuth } from './auth/AuthContext';
import Layout from './components/Layout';
import AuditPage from './pages/AuditPage';
import CategoriesPage from './pages/CategoriesPage';
import DashboardPage from './pages/DashboardPage';
import LoginPage from './pages/LoginPage';
import PeoplePage from './pages/PeoplePage';
import ReportDetailPage from './pages/ReportDetailPage';
import ReportsPage from './pages/ReportsPage';
import SettingsPage from './pages/SettingsPage';

function Protected({ adminOnly = false, children }) {
  const { user, loading, isAdmin } = useAuth();
  if (loading) return <div className="empty">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  if (adminOnly && !isAdmin) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route
          path="/"
          element={
            <Protected>
              <Layout />
            </Protected>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="reports" element={<ReportsPage />} />
          <Route path="reports/:id" element={<ReportDetailPage />} />
          <Route
            path="people"
            element={
              <Protected adminOnly>
                <PeoplePage />
              </Protected>
            }
          />
          <Route
            path="categories"
            element={
              <Protected adminOnly>
                <CategoriesPage />
              </Protected>
            }
          />
          <Route
            path="audit"
            element={
              <Protected adminOnly>
                <AuditPage />
              </Protected>
            }
          />
          <Route
            path="settings"
            element={
              <Protected adminOnly>
                <SettingsPage />
              </Protected>
            }
          />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  );
}
