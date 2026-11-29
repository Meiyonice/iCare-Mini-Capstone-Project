import { NavLink, Outlet, useLocation } from 'react-router-dom';

import logoPale from '../assets/brand/logo-pale.png';
import { useAuth } from '../auth/AuthContext';

const NAV = [
  { to: '/', label: 'Dashboard', end: true, icon: '▦', roles: ['admin', 'personnel'] },
  { to: '/reports', label: 'Reports', icon: '🗂', roles: ['admin', 'personnel'] },
  { to: '/people', label: 'People', icon: '👥', roles: ['admin'] },
  { to: '/categories', label: 'Categories', icon: '🏷', roles: ['admin'] },
  { to: '/audit', label: 'Audit log', icon: '🧾', roles: ['admin'] },
  { to: '/settings', label: 'Settings', icon: '⚙', roles: ['admin'] },
];

const TITLES = {
  '/': ['Dashboard', 'An overview of reports in your scope'],
  '/reports': ['Reports', 'Search, filter and manage submitted reports'],
  '/people': ['People', 'Personnel accounts and student access'],
  '/categories': ['Categories', 'Report categories shown to students'],
  '/audit': ['Audit log', 'Who viewed or changed what'],
  '/settings': ['Settings', 'Grace periods and notification timing'],
};

export default function Layout() {
  const { user, logout, isAdmin } = useAuth();
  const location = useLocation();

  const role = user?.role || 'personnel';
  const items = NAV.filter((item) => item.roles.includes(role));
  const base = location.pathname.startsWith('/reports/') ? '/reports' : location.pathname;
  const [title, subtitle] = TITLES[base] || ['iCare', ''];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          {/* The pale mark is the one that reads on the dark sidebar. */}
          <img src={logoPale} alt="" />
          <div>
            <strong>iCare</strong>
            <span>You Share, I Care</span>
          </div>
        </div>

        <nav className="nav">
          <span className="nav-section">Workspace</span>
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
            >
              <span aria-hidden>{item.icon}</span>
              {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-user">
          <strong>{user?.full_name || user?.username}</strong>
          <span>{isAdmin ? 'Administrator' : 'School personnel'}</span>
          <button type="button" onClick={logout}>
            Log out
          </button>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div>
            <h1>{title}</h1>
            {subtitle ? <p>{subtitle}</p> : null}
          </div>
          <div className="row">
            <span className="muted topbar-date" style={{ fontSize: 12 }}>
              {new Date().toLocaleDateString('en-US', {
                weekday: 'long',
                month: 'long',
                day: 'numeric',
              })}
            </span>
          </div>
        </header>

        <main className="content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
