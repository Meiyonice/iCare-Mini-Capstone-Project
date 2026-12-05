import { useCallback, useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';

import logoPale from '../assets/brand/logo-pale.png';
import { useAuth } from '../auth/AuthContext';
import { setSidebarState, sidebarState } from '../preferences';
import Icon from './Icon';
import NotificationBell from './NotificationBell';
import PasswordChangeGate from './PasswordChangeGate';
import ProfileMenu from './ProfileMenu';

// Grouped by what the person is doing: day-to-day case work, read-only
// oversight of what happened, then the configuration that shapes both.
const NAV = [
  {
    section: 'Workspace',
    items: [
      { to: '/', label: 'Dashboard', icon: 'dashboard', end: true, roles: ['admin', 'personnel', 'coordinator'] },
      { to: '/triage', label: 'Triage', icon: 'filter', roles: ['admin', 'coordinator'] },
      { to: '/pool', label: 'Report pool', icon: 'activity', roles: ['admin', 'personnel', 'coordinator'] },
      // The list people return to all day sits above the occasional actions.
      { to: '/reports', label: 'Reports', icon: 'reports', roles: ['admin', 'personnel', 'coordinator'] },
      { to: '/transfers', label: 'Transfers', icon: 'restore', roles: ['admin', 'personnel', 'coordinator'] },
      { to: '/messages', label: 'Messages', icon: 'message', roles: ['admin', 'personnel', 'coordinator'] },
      // Staff and coordinators receive administrator announcements but have no
      // management page; this is their read-only inbox for them.
      { to: '/notices', label: 'Announcements', icon: 'megaphone', roles: ['personnel', 'coordinator'] },
      { to: '/disclosure', label: 'Disclosure', icon: 'lock', roles: ['admin', 'coordinator'], approver: true },
    ],
  },
  {
    section: 'Oversight',
    items: [
      // Coordinators get the report-workflow slice of the same immutable trail;
      // the API decides what they may query.
      { to: '/audit', label: 'Audit log', icon: 'audit', roles: ['admin', 'coordinator'] },
      { to: '/security', label: 'Security log', icon: 'security', roles: ['admin'] },
      { to: '/system', label: 'System metrics', icon: 'metrics', roles: ['admin'] },
    ],
  },
  {
    section: 'Administration',
    items: [
      { to: '/announcements', label: 'Announcements', icon: 'megaphone', roles: ['admin'] },
      { to: '/people', label: 'People & access', icon: 'accounts', roles: ['admin'] },
      { to: '/permissions', label: 'Role permissions', icon: 'key', roles: ['admin'] },
      { to: '/categories', label: 'Categories', icon: 'categories', roles: ['admin'] },
      { to: '/settings', label: 'Settings', icon: 'settings', roles: ['admin'] },
    ],
  },
];

const TITLES = {
  '/': ['Dashboard', 'An overview of reports in your scope'],
  '/triage': ['Triage', 'Unassigned work, acknowledgement, overdue cases and workload'],
  '/pool': ['Report pool', 'Unassigned reports — first come, first served'],
  '/transfers': ['Transfers', 'Requests to hand a report to another handler'],
  '/permissions': ['Role permissions', 'What each role may do across iCare'],
  '/disclosure': ['Identity disclosure', 'Two-person approval for anonymous reporter identity'],
  '/reports': ['Reports', 'Search, filter and manage submitted reports'],
  '/messages': ['Messages', 'Conversations with students about their reports'],
  '/notices': ['Announcements', 'Notices sent to your account'],
  '/account': ['Account', 'Your profile, appearance and security'],
  '/people': ['People & access', 'Staff accounts, student access and account lifecycle'],
  '/categories': ['Categories', 'Report categories shown to students'],
  '/announcements': [
    'Announcements',
    'Compose, publish and revoke notices for an audience',
  ],
  '/audit': ['Audit log', 'Every recorded action, grouped by day'],
  '/security': ['Security log', 'Sign-ins, failed attempts and security-sensitive actions'],
  '/system': ['System metrics', 'Measured service health, storage and activity'],
  '/settings': ['Settings', 'Grace periods, handling targets and reminders'],
};

export default function Layout() {
  const { user, logout, isApprover } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(() => sidebarState() === 'collapsed');
  const [mobileOpen, setMobileOpen] = useState(false);
  const navRef = useRef(null);
  // The rail hides its scrollbar, so these two fades are the only cue that
  // more destinations continue above or below the visible rows.
  const [navEdges, setNavEdges] = useState({ above: false, below: false });

  const syncNavOverflow = useCallback(() => {
    const node = navRef.current;
    if (!node) return;
    const above = node.scrollTop > 8;
    const below = node.scrollHeight - node.scrollTop - node.clientHeight > 8;
    setNavEdges((current) =>
      current.above === above && current.below === below ? current : { above, below },
    );
  }, []);

  useEffect(() => {
    syncNavOverflow();
    const node = navRef.current;
    if (!node) return undefined;
    node.addEventListener('scroll', syncNavOverflow, { passive: true });
    window.addEventListener('resize', syncNavOverflow);
    return () => {
      node.removeEventListener('scroll', syncNavOverflow);
      window.removeEventListener('resize', syncNavOverflow);
    };
  }, [syncNavOverflow, collapsed, mobileOpen, user?.role]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  // The Account page can switch remembering on or off. Turning it off expands
  // the rail now and forgets the saved state for the next visit; turning it on
  // records whatever state the person is currently looking at.
  useEffect(() => {
    const onRemember = (event) => {
      if (event.detail) setSidebarState(collapsed ? 'collapsed' : 'expanded');
      else setCollapsed(false);
    };
    window.addEventListener('icare:sidebar-remember', onRemember);
    return () => window.removeEventListener('icare:sidebar-remember', onRemember);
  }, [collapsed]);

  const toggleSidebar = () => {
    const next = !collapsed;
    setCollapsed(next);
    setSidebarState(next ? 'collapsed' : 'expanded');
  };

  const role = user?.role || 'personnel';
  const isReportDetail = /^\/reports\/\d+/.test(location.pathname);
  const isAnnouncementDetail = /^\/announcements\/\d+/.test(location.pathname);
  const base = isReportDetail
    ? '/reports'
    : isAnnouncementDetail
      ? '/announcements'
      : location.pathname;
  const [title, subtitle] = isReportDetail
    ? ['Report details', 'Review the concern and manage the case']
    : isAnnouncementDetail
      ? ['Announcement', 'Read the full notice sent to your account']
      : TITLES[base] || ['iCare', ''];

  // Each route names itself in the browser tab, which is also what screen
  // readers announce when the page changes.
  useEffect(() => {
    document.title = `${title} · iCare`;
  }, [title]);

  return (
    <div
      className={`app-shell${collapsed ? ' sidebar-collapsed' : ''}${mobileOpen ? ' nav-open' : ''}`}
    >
      {/* First tab stop: keyboard users can jump past the whole navigation. */}
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <button
        type="button"
        className="sidebar-scrim"
        aria-label="Close navigation"
        onClick={() => setMobileOpen(false)}
      />

      <aside className="sidebar">
        <div className="sidebar-head">
          <NavLink to="/" className="sidebar-brand" onClick={() => setMobileOpen(false)}>
            {/* The pale mark is the one that reads on the dark sidebar. */}
            <img src={logoPale} alt="" />
            <span className="brand-text">
              <strong>iCare</strong>
              <span>You Share, I Care</span>
            </span>
          </NavLink>
        </div>

        {/* Its own row keeps the control in the same place in both rail states,
            so expanding and collapsing never reflows the header. */}
        <button
          type="button"
          className="sidebar-toggle"
          onClick={toggleSidebar}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!collapsed}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          <span className="nav-icon" aria-hidden>
            <Icon name={collapsed ? 'chevron-right' : 'chevron-left'} size={16} />
          </span>
          {/* The label is hidden once the rail is closed, so it stays constant
              instead of switching to "Expand" while it is still fading out. */}
          <span className="nav-label">Collapse</span>
        </button>

        <div className="nav-wrap">
          {/* Says a destination is hidden above the visible rows. */}
          <span
            className={`nav-edge-hint top${navEdges.above ? ' visible' : ''}`}
            aria-hidden="true"
          >
            <Icon name="chevron-up" size={14} />
          </span>
          {/* Says a destination is hidden below the visible rows. */}
          <span
            className={`nav-edge-hint bottom${navEdges.below ? ' visible' : ''}`}
            aria-hidden="true"
          >
            <Icon name="chevron-down" size={14} />
          </span>
          <nav className="nav" ref={navRef}>
          {NAV.map((group) => {
            const items = group.items.filter(
              (item) => item.roles.includes(role) && (!item.approver || isApprover),
            );
            if (items.length === 0) return null;
            return (
              <div className="nav-group" key={group.section}>
                <span className="nav-section">{group.section}</span>
                {items.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    // The rail hides the visible label, so the link keeps an
                    // explicit accessible name; the title is the hover tooltip.
                    aria-label={item.label}
                    title={collapsed ? item.label : undefined}
                    className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
                  >
                    <span className="nav-icon" aria-hidden>
                      <Icon name={item.icon} size={19} />
                    </span>
                    <span className="nav-label">{item.label}</span>
                  </NavLink>
                ))}
              </div>
            );
          })}
          </nav>
        </div>

        <div className="sidebar-foot">
          {/* The footer used to carry the avatar, name and role. The Account
              tab covers all three, so the footer links straight to it. */}
          <NavLink
            to="/account"
            aria-label="Account"
            title={collapsed ? 'Account' : undefined}
            className={({ isActive }) => `nav-item sidebar-account${isActive ? ' active' : ''}`}
          >
            <span className="nav-icon" aria-hidden>
              <Icon name="user" size={18} />
            </span>
            <span className="nav-label">Account</span>
          </NavLink>
          <button
            type="button"
            className="sidebar-logout"
            onClick={() => {
              logout();
              navigate('/login', { replace: true });
            }}
            aria-label="Log out"
            title={collapsed ? 'Log out' : undefined}
          >
            <span className="nav-icon" aria-hidden>
              <Icon name="logout" size={16} />
            </span>
            <span className="nav-label">Log out</span>
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn menu-btn"
              onClick={() => setMobileOpen((value) => !value)}
              aria-label="Open navigation"
            >
              <Icon name="menu" size={20} />
            </button>
            <div className="topbar-heading">
              <div className="crumbs" aria-label="Breadcrumb">
                <NavLink to="/">iCare</NavLink>
                <Icon name="chevron-right" size={12} />
                {isReportDetail ? (
                  <>
                    <NavLink to="/reports">Reports</NavLink>
                    <Icon name="chevron-right" size={12} />
                    <span>Detail</span>
                  </>
                ) : isAnnouncementDetail ? (
                  <>
                    <NavLink to={role === 'admin' ? '/announcements' : '/notices'}>
                      Announcements
                    </NavLink>
                    <Icon name="chevron-right" size={12} />
                    <span>Detail</span>
                  </>
                ) : (
                  <span>{title}</span>
                )}
              </div>
              <h1>{title}</h1>
              {subtitle ? <p>{subtitle}</p> : null}
            </div>
          </div>

          <div className="topbar-actions">
            <span className="topbar-date">
              {new Date().toLocaleDateString('en-US', {
                weekday: 'short',
                month: 'short',
                day: 'numeric',
              })}
            </span>
            <NotificationBell />
            <ProfileMenu />
          </div>
        </header>

        <main className="content" id="main-content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>

      {user?.must_change_password ? <PasswordChangeGate /> : null}
    </div>
  );
}
