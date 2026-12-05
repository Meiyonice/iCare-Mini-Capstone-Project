import { Component } from 'react';

/**
 * Keeps a render exception inside one panel of the dashboard.
 *
 * Without this, React unmounts the whole tree and the staff member sees an
 * empty content area with no explanation and no way back.
 */
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    // Visible in the browser console; no backend endpoint collects it.
    console.error('iCare page error:', error, info?.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="empty" role="alert">
        <p>Something went wrong while drawing this page.</p>
        <p>Reload the page to try again. If it keeps happening, tell an administrator what you were doing.</p>
        <button type="button" className="btn" onClick={() => window.location.reload()}>
          Reload
        </button>
      </div>
    );
  }
}
