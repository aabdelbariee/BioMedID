import { api, clearAccessToken, setAccessToken } from './api.js';

const state = {
  phase: 'signed_out',
  partialToken: null,
  actor: null,
  error: null,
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
  try {
    const result = await api.login(staffId.trim(), password);
    update({ phase: 'mfa', partialToken: result.partial_token, error: null });
  } catch (error) {
    update({ error: error.status === 401 ? new Error('Identifiant ou mot de passe incorrect.') : error });
  }
}

export async function verifyMfa(code) {
  if (!state.partialToken) throw new Error('Session MFA manquante');
  try {
    const result = await api.verifyMfa(state.partialToken, code.trim());
    setAccessToken(result.token);
    const actor = await api.me();
    update({ phase: 'authenticated', partialToken: null, actor, error: null });
  } catch (error) {
    clearAccessToken();
    if (state.phase === 'mfa') {
      update({ error: error.status === 401 ? new Error('Code refusé ou délai dépassé. Vérifiez le code ou reconnectez-vous.') : error });
    }
  }
}

export async function signOut() {
  const logout = api.logout();
  clearSession();
  try { await logout; } catch {
    if (state.phase === 'signed_out') update({ error: new Error('Session locale fermée. Révocation non confirmée par le serveur.') });
  }
}

export function clearSession(error = null) {
  clearAccessToken();
  update({ phase: 'signed_out', partialToken: null, actor: null, error });
}
