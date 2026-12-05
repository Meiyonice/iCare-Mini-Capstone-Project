import { Navigate, Route, Routes } from 'react-router-dom';

import { AuthProvider, useAuth } from './auth/AuthContext';
import ErrorBoundary from './components/ErrorBoundary';
import Layout from './components/Layout';
import AssignmentPoolPage from './pages/AssignmentPoolPage';
import AuditPage from './pages/AuditPage';
import AccountPage from './pages/AccountPage';
import AnnouncementDetailPage from './pages/AnnouncementDetailPage';
import AnnouncementsPage from './pages/AnnouncementsPage';
import CategoriesPage from './pages/CategoriesPage';
import CoordinatorDashboardPage from './pages/CoordinatorDashboardPage';
import DashboardPage from './pages/DashboardPage';
import DisclosurePage from './pages/DisclosurePage';
import LoginPage from './pages/LoginPage';
import MessagesPage from './pages/MessagesPage';
import NoticesPage from './pages/NoticesPage';
import PeoplePage from './pages/PeoplePage';
import ReportDetailPage from './pages/ReportDetailPage';
import ReportsPage from './pages/ReportsPage';
import RolePermissionsPage from './pages/RolePermissionsPage';
import TransfersPage from './pages/TransfersPage';
import SecurityPage from './pages/SecurityPage';
import SettingsPage from './pages/SettingsPage';
import SystemPage from './pages/SystemPage';

function Protected({ adminOnly = false, approverOnly = false, roles = null, children }) {
  const { user, loading, isAdmin, isApprover } = useAuth();
  if (loading) return <div className="empty">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  // This portal is staff-only: a student account is never given the shell,
  // even when the password happens to match (the API would 403 every call).
  if (user.role === 'student') return <Navigate to="/login" replace />;
  if (adminOnly && !isAdmin) return <Navigate to="/" replace />;
  if (approverOnly && !isApprover) return <Navigate to="/" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  return (
    <AuthProvider>
      <ErrorBoundary>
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
            path="pool"
            element={
              <Protected roles={['admin', 'personnel', 'coordinator']}>
                <AssignmentPoolPage />
              </Protected>
            }
          />
          <Route
            path="transfers"
            element={
              <Protected roles={['admin', 'personnel', 'coordinator']}>
                <TransfersPage />
              </Protected>
            }
          />
          <Route
            path="permissions"
            element={
              <Protected adminOnly>
                <RolePermissionsPage />
              </Protected>
            }
          />
          <Route
            path="messages"
            element={
              <Protected roles={['admin', 'personnel', 'coordinator']}>
                <MessagesPage />
              </Protected>
            }
          />
          <Route
            path="triage"
            element={
              <Protected roles={['coordinator', 'admin']}>
                <CoordinatorDashboardPage />
              </Protected>
            }
          />
          <Route
            path="disclosure"
            element={
              <Protected approverOnly>
                <DisclosurePage />
              </Protected>
            }
          />
          <Route
            path="account"
            element={
              <Protected>
                <AccountPage />
              </Protected>
            }
          />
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
            path="announcements"
            element={
              <Protected adminOnly>
                <AnnouncementsPage />
              </Protected>
            }
          />
          <Route
            path="announcements/:id"
            element={
              <Protected>
                <AnnouncementDetailPage />
              </Protected>
            }
          />
          <Route
            path="notices"
            element={
              <Protected roles={['personnel', 'coordinator']}>
                <NoticesPage />
              </Protected>
            }
          />
          <Route
            path="audit"
            element={
              <Protected roles={['admin', 'coordinator']}>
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
          <Route
            path="security"
            element={
              <Protected adminOnly>
                <SecurityPage />
              </Protected>
            }
          />
          <Route
            path="system"
            element={
              <Protected adminOnly>
                <SystemPage />
              </Protected>
            }
          />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ErrorBoundary>
    </AuthProvider>
  );
}
