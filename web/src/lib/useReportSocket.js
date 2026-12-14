import { useEffect, useRef } from 'react';

import { BASE_URL, getSession } from '../api/client';

const MAX_RETRY_MS = 15_000;

/**
 * The WebSocket address for one report conversation.
 *
 * In production the API is HTTPS, so the socket must be `wss://`. In local
 * development the same rule turns `http://127.0.0.1:8000` into `ws://…`.
 */
export function reportSocketUrl(reportId) {
  const wsBase = BASE_URL.replace(/\/+$/, '')
    .replace(/^https:/i, 'wss:')
    .replace(/^http:/i, 'ws:');
  return `${wsBase}/ws/reports/${reportId}/`;
}

/**
 * Keep one conversation open over a WebSocket.
 *
 * The socket is a doorbell: it delivers `{ event, report }` and the caller then
 * reloads the thread through the REST API. Authentication is the first message,
 * because a browser WebSocket cannot send an Authorization header and a token
 * in the URL would land in logs and history.
 *
 * `onEvent` may change between renders without reconnecting. A dropped socket
 * reconnects with exponential backoff, and a fresh access token is read from
 * the session on every attempt, so a token refreshed by the REST layer is used.
 */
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
        // A failed handshake ends with onclose; closing here avoids waiting for
        // the browser's own timeout.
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
