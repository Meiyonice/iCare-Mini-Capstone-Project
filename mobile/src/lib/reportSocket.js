import { useEffect, useRef } from 'react';
import { AppState } from 'react-native';

import { API_URL } from './config';
import { getSession } from './session';

const MAX_RETRY_MS = 15_000;

export function reportSocketUrl(reportId) {
  const wsBase = API_URL.replace(/\/+$/, '')
    .replace(/^https:/i, 'wss:')
    .replace(/^http:/i, 'ws:');
  return `${wsBase}/ws/reports/${reportId}/`;
}

export function useReportSocket(reportId, onEvent, enabled = true) {
  const handlerRef = useRef(onEvent);

  useEffect(() => {
    handlerRef.current = onEvent;
  }, [onEvent]);

  useEffect(() => {
    if (!enabled || !reportId) return undefined;

    let socket = null;
    let retry = 0;
    let retryTimer = null;
    let stopped = false;
    let connectedBefore = false;

    const scheduleRetry = () => {
      if (stopped) return;
      const delay = Math.min(1000 * 2 ** retry, MAX_RETRY_MS);
      retry += 1;
      retryTimer = setTimeout(connect, delay);
    };

    const connect = () => {
      if (stopped) return;
      const { access } = getSession();
      if (!access) return;

      socket = new WebSocket(reportSocketUrl(reportId));
      socket.onopen = () => {
        retry = 0;
        socket.send(JSON.stringify({ type: 'authenticate', token: access }));
        if (connectedBefore) {
          handlerRef.current?.({ event: 'reconnected', report: reportId });
        }
        connectedBefore = true;
      };
      socket.onmessage = (message) => {
        let data;
        try {
          data = JSON.parse(message.data);
        } catch {
          return;
        }
        if (data?.event) handlerRef.current?.(data);
      };
      socket.onclose = () => {
        if (!stopped) scheduleRetry();
      };
      socket.onerror = () => {
        socket?.close();
      };
    };

    const subscription = AppState.addEventListener('change', (state) => {
      if (state !== 'active') return;
      if (socket && socket.readyState === WebSocket.OPEN) return;
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      retry = 0;
      connect();
    });

    connect();

    return () => {
      stopped = true;
      subscription.remove();
      if (retryTimer) clearTimeout(retryTimer);
      if (socket) {
        socket.onclose = null;
        socket.onerror = null;
        socket.close();
      }
    };
  }, [enabled, reportId]);
}
