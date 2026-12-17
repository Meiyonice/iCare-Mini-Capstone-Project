import { useEffect, useRef } from 'react';

import { BASE_URL, getSession } from '../api/client';

const MAX_RETRY_MS = 15_000;

export function reportSocketUrl(reportId) {
  const wsBase = BASE_URL.replace(/\/+$/, '')
    .replace(/^https:/i, 'wss:')
    .replace(/^http:/i, 'ws:');
  return `${wsBase}/ws/reports/${reportId}/`;
}

export function useReportSocket(reportId, onEvent, { enabled = true } = {}) {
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

    connect();

    return () => {
      stopped = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (socket) {
        socket.onclose = null;
        socket.onerror = null;
        socket.close();
      }
    };
  }, [enabled, reportId]);
}
