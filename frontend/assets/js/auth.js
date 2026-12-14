import { api, clearAccessToken, setAccessToken } from './api.js';

const state = {
  phase: 'signed_out',
  partialToken: null,
  actor: null,
  error: null,
  busy: false,
};
const listeners = new Set();

function snapshot() {
  return { ...state };
}

function notify() {
  const current = snapshot();
  listeners.forEach((listener) => listener(current));
}

function update(values) {
  Object.assign(state, values);
  notify();
}

export function subscribe(listener) {
  listeners.add(listener);
  listener(snapshot());
  return () => listeners.delete(listener);
}

export function currentAuth() {
  return snapshot();
}

export async function startLogin(staffId, password) {
  update({ busy: true, error: null });
  try {
    const result = await api.login(staffId.trim(), password);
    update({ phase: 'mfa', partialToken: result.partial_token, busy: false, error: null });
    return result;
  } catch (error) {
    update({ busy: false, error });
    throw error;
  }
}

export async function verifyMfa(code) {
  if (!state.partialToken) throw new Error('Session MFA manquante');
  update({ busy: true, error: null });
  try {
    const result = await api.verifyMfa(state.partialToken, code.trim());
    setAccessToken(result.token);
    const actor = await api.me();
    update({ phase: 'authenticated', partialToken: null, actor, busy: false, error: null });
    return actor;
  } catch (error) {
    clearAccessToken();
    update({ busy: false, error });
    throw error;
  }
}

export async function refreshActor() {
  if (state.phase !== 'authenticated') return null;
  try {
    const actor = await api.me();
    update({ actor, error: null });
    return actor;
  } catch (error) {
    clearSession();
    throw error;
  }
}

export async function signOut({ notifyServer = true } = {}) {
  const wasAuthenticated = state.phase === 'authenticated';
  if (notifyServer && wasAuthenticated) {
    try { await api.logout(); } catch { /* La révocation côté serveur reste idempotente. */ }
  }
  clearSession();
}

export function clearSession() {
  clearAccessToken();
  update({ phase: 'signed_out', partialToken: null, actor: null, error: null, busy: false });
}
