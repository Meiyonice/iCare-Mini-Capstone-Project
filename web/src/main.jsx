import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';

import App from './App.jsx';
import { applyMotionPreference } from './preferences.js';
import './styles/tokens.css';
import './styles/global.css';
import './styles/app.css';
import './styles/screens.css';

// A device preference, so it is applied before the first paint.
applyMotionPreference();

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);
