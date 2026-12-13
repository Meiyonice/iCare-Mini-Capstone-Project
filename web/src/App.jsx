import { useEffect } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';

import { djangoAdminUrl } from './api/client';
import { AuthProvider, useAuth } from './auth/AuthContext';
import ErrorBoundary from './components/ErrorBoundary';
import Layout from './components/Layout';
import AuditPage from './pages/AuditPage';
import AccountPage from './pages/AccountPage';
import AnnouncementDetailPage from './pages/AnnouncementDetailPage';
import AnnouncementsPage from './pages/AnnouncementsPage';
import DashboardPage from './pages/DashboardPage';
import DepartmentsPage from './pages/DepartmentsPage';
import ForgotPasswordPage from './pages/ForgotPasswordPage';
import HelpPage from './pages/HelpPage';
import LoginPage from './pages/LoginPage';
import ResetPasswordPage from './pages/ResetPasswordPage';
import StaffInvitationPage from './pages/StaffInvitationPage';
import VerifyEmailPage from './pages/VerifyEmailPage';
import MessagesPage from './pages/MessagesPage';
import NoticesPage from './pages/NoticesPage';
import PeoplePage from './pages/PeoplePage';
import ReportDetailPage from './pages/ReportDetailPage';
import ReportsPage from './pages/ReportsPage';
import SecurityPage from './pages/SecurityPage';
import SettingsPage from './pages/SettingsPage';
import SystemPage from './pages/SystemPage';
import { installEnterToAdvance } from './lib/keyboard';

/**
 * The dashboard already owns common staff paths, so a bookmarked Django admin
 * URL is forwarded to the API host's back office. Django's admin is mounted at
 * `/django-admin/`, not `/admin/`, which stays available to the dashboard.
 */
function DjangoAdminRedirect() {
  useEffect(() => {
    window.location.replace(djangoAdminUrl());
  }, []);
  return <div className="empty">Opening Django administration…</div>;
}

function Protected({ adminOnly = false, children }) {
  const { user, loading, isAdmin } = useAuth();
  if (loading) return <div className="empty">Loading…</div>;
  if (!user) return <Navigate to="/login" replace />;
  // This portal is staff-only: a student account is never given the shell,
  // even when the password happens to match (the API would 403 every call).
  if (user.role === 'student') return <Navigate to="/login" replace />;
  if (adminOnly && !isAdmin) return <Navigate to="/" replace />;
  return children;
}

export default function App() {
  // Enter moves to the next field instead of submitting a half-filled form.
  // Installed once for the whole app; textareas and buttons are left alone.
  useEffect(() => installEnterToAdvance(), []);

  return (
    <AuthProvider>
      <ErrorBoundary>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          {/* Public: an invited staff member has no account yet. */}
          <Route path="/staff-invitation" element={<StaffInvitationPage />} />

          {/* The low-level Django back office, not the iCare dashboard. `/admin`
              is left alone so the dashboard can use it for its own admin view. */}
          <Route path="/django-admin/*" element={<DjangoAdminRedirect />} />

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
            <Route path="messages" element={<MessagesPage />} />
            <Route path="account" element={<AccountPage />} />
            <Route path="notices" element={<NoticesPage />} />
            <Route path="help" element={<HelpPage />} />

            <Route path="audit" element={<Protected adminOnly><AuditPage /></Protected>} />
            <Route path="security" element={<Protected adminOnly><SecurityPage /></Protected>} />
            <Route path="system" element={<Protected adminOnly><SystemPage /></Protected>} />
            <Route path="announcements" element={<Protected adminOnly><AnnouncementsPage /></Protected>} />
            <Route path="announcements/:id" element={<AnnouncementDetailPage />} />
            <Route path="people" element={<Protected adminOnly><PeoplePage /></Protected>} />
            <Route path="departments" element={<Protected adminOnly><DepartmentsPage /></Protected>} />
            <Route path="settings" element={<Protected adminOnly><SettingsPage /></Protected>} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ErrorBoundary>
    </AuthProvider>
  );
}
