let session = { access: null, refresh: null };

export function setSession(next) {
  session = { access: next.access ?? null, refresh: next.refresh ?? null };
}

export function getSession() {
  return session;
}
