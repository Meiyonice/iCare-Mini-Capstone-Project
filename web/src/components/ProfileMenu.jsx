import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { useAuth } from '../auth/AuthContext';
import Avatar from './Avatar';
import Icon from './Icon';

/**
 * Topbar account menu. It is a menu, not a second settings surface: every
 * option routes to the one Account page, where Profile, Personalization and
 * Security live together.
 */
export default function ProfileMenu() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    const onClick = (event) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target)) setOpen(false);
    };
    document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open]);

  const go = (section) => {
    setOpen(false);
    // Navigating to the page you are already on would push a duplicate history
    // entry, so same-page links only move the section.
    navigate(section ? `/account?section=${section}` : '/account');
  };

  const signOut = async () => {
    setOpen(false);
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="profile-wrap" ref={wrapRef}>
      <button
        type="button"
        className="profile-trigger"
        onClick={() => setOpen((value) => !value)}
        aria-label="Account menu"
        aria-expanded={open}
        aria-haspopup="true"
      >
        <Avatar user={user} size={36} />
        <span className="profile-trigger-name">
          <strong>{user?.full_name || user?.username}</strong>
          <span>{user?.role_label}</span>
        </span>
        <span className={`profile-caret${open ? ' open' : ''}`} aria-hidden>
          <Icon name="chevron" size={14} />
        </span>
      </button>

      {open ? (
        <div className="dropdown profile-dropdown">
          <div className="dropdown-head">
            <Avatar user={user} size={44} />
            <div>
              <strong>{user?.full_name || user?.username}</strong>
              <span className="muted">
                {user?.username} · {user?.role_label}
              </span>
            </div>
          </div>
          <button type="button" className="dropdown-item" onClick={() => go('profile')}>
            <Icon name="user" size={16} /> Profile
          </button>
          <button
            type="button"
            className="dropdown-item"
            onClick={() => go('personalization')}
          >
            <Icon name="moon" size={16} /> Appearance
          </button>
          <button type="button" className="dropdown-item" onClick={() => go('security')}>
            <Icon name="lock" size={16} /> Change password
          </button>
          <div className="dropdown-sep" />
          <button type="button" className="dropdown-item danger" onClick={signOut}>
            <Icon name="logout" size={16} /> Log out
          </button>
        </div>
      ) : null}
    </div>
  );
}
