/** Client HTTP unique pour l'API FastAPI BioMed-ID. */

const API_PREFIX = '';
const DEFAULT_TIMEOUT_MS = 30_000;
let accessToken = null;

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'NETWORK_ERROR', details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function setAccessToken(token) {
  accessToken = token || null;
}

export function clearAccessToken() {
  accessToken = null;
}

export function hasAccessToken() {
  return Boolean(accessToken);
}

function userMessage(code, fallback) {
  const messages = {
    UNAUTHORIZED: 'La session est absente, invalide ou expirée.',
    MFA_REQUIRED: 'La validation TOTP est requise pour cette opération.',
    ACCOUNT_LOCKED: 'Compte temporairement verrouillé. Réessayez plus tard.',
    FORBIDDEN: 'Votre rôle ne permet pas cette opération.',
    SEARCH_NOT_AUTHORIZED: 'La recherche est refusée : une autorisation médicale valide est requise.',
    AUTHORIZATION_EXPIRED: 'L’autorisation médicale a expiré.',
    AUTHORIZATION_ALREADY_USED: 'Cette autorisation a déjà été consommée.',
    REPLAY_DETECTED: 'La requête a été refusée car elle semble rejouée. Relancez l’action.',
    INVALID_INPUT: 'Les données saisies ou le fichier ne respectent pas le contrat attendu.',
    NOT_FOUND: 'La ressource demandée est introuvable dans le périmètre autorisé.',
    SERVICE_UNAVAILABLE: 'Le service biométrique est indisponible ou mal configuré.',
    CASE_NOT_OPEN: 'Le cas d’urgence n’est plus ouvert.',
    CASE_GALLERY_MISMATCH: 'La galerie ne correspond pas au cas d’urgence.',
    GALLERY_NOT_ACTIVE: 'La galerie demandée n’est pas active.',
    SUMMARY_ACCESS_DENIED: 'L’accès au résumé médical est refusé par le serveur.',
  };
  return messages[code] || fallback || 'Une erreur inattendue est survenue.';
}

async function parseResponse(response) {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try { return await response.json(); } catch { return null; }
  }
  const text = await response.text();
  return text ? { message: text } : null;
}

function combineAbortSignals(signal, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort('timeout'), timeoutMs);
  const forward = () => controller.abort(signal?.reason || 'cancelled');
  if (signal) {
    if (signal.aborted) forward();
    else signal.addEventListener('abort', forward, { once: true });
  }
  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', forward);
    },
  };
}

export async function request(path, {
  method = 'GET',
  body,
  headers: providedHeaders,
  antiReplay = false,
  skipAuth = false,
  token,
  signal,
  timeoutMs = DEFAULT_TIMEOUT_MS,
} = {}) {
  const headers = new Headers(providedHeaders || {});
  const bearer = token || accessToken;
  if (bearer && (!skipAuth || token)) headers.set('Authorization', `Bearer ${bearer}`);
  if (antiReplay) {
    headers.set('X-Request-Id', 'web-' + crypto.getRandomValues(new Uint32Array(4)).join('-'));
    headers.set('X-Timestamp', String(Date.now() / 1000));
  }

  let serializedBody = body;
  if (body !== undefined && body !== null && !(body instanceof FormData) && !(body instanceof Blob)) {
    headers.set('Content-Type', 'application/json');
    serializedBody = JSON.stringify(body);
  }

  const abort = combineAbortSignals(signal, timeoutMs);
  let response, payload;
  try {
    response = await fetch(`${API_PREFIX}${path}`, {
      method,
      headers,
      body: serializedBody,
      signal: abort.signal,
      credentials: 'same-origin',
      cache: 'no-store',
    });
    payload = await parseResponse(response);
  } catch (error) {
    if (abort.signal.aborted || error?.name === 'AbortError') {
      throw new ApiError('La requête a été annulée ou a dépassé le délai.', { code: 'REQUEST_TIMEOUT' });
    }
    throw new ApiError('API inaccessible. Vérifiez que le serveur FastAPI est démarré.', { code: 'NETWORK_ERROR' });
  } finally {
    abort.cleanup();
  }

  if (!response.ok) {
    const error = payload?.error || {};
    const code = error.code || payload?.code || `HTTP_${response.status}`;
    const fallback = response.status >= 500 ? 'Service indisponible. Réessayez dans un instant.'
      : error.message || `La requête a échoué (${response.status}).`;
    const apiError = new ApiError(userMessage(code, fallback), { status: response.status, code, details: payload });
    if (response.status === 401 && !skipAuth && bearer && bearer === accessToken) {
      window.dispatchEvent(new CustomEvent('biomed:session-expired', { detail: { code } }));
    }
    throw apiError;
  }
  if (!payload) throw new ApiError('Réponse du service illisible.', { code: 'INVALID_RESPONSE' });
  return payload;
}

export const api = {
  login: (staffId, password) => request('/auth/login', { method: 'POST', body: { staff_id: staffId, password }, skipAuth: true }),
  verifyMfa: (partialToken, code) => request('/auth/mfa/verify', {
    method: 'POST', body: { code }, token: partialToken, skipAuth: true,
  }),
  me: () => request('/auth/me'),
  logout: () => request('/auth/logout', { method: 'POST' }),
  health: (signal) => request('/health', { signal, skipAuth: true, timeoutMs: 6000 }),
  overview: (days, signal) => request('/dashboard/overview?days=' + days, { signal }),
  createPatient: (payload) => request('/patients', { method: 'POST', body: payload }),
  getPatient: (patientId) => request(`/patients/${encodeURIComponent(patientId)}`),
  enroll: (patientId, { galleryId, face, fingerprint, replaceExisting = false }) => {
    const form = new FormData();
    form.append('gallery_id', galleryId);
    form.append('replace_existing', String(Boolean(replaceExisting)));
    if (face) form.append('face', face, face.name);
    if (fingerprint) form.append('fingerprint', fingerprint, fingerprint.name);
    return request(`/patients/${encodeURIComponent(patientId)}/enroll`, { method: 'POST', body: form });
  },
  createCase: (payload) => request('/emergencies', { method: 'POST', body: payload }),
  getCase: (caseId) => request(`/emergencies/${encodeURIComponent(caseId)}`),
  reviewCase: (caseId) => request(`/emergencies/${encodeURIComponent(caseId)}/review`),
  authorizeSearch: (caseId, medicalReason) => request('/emergencies/authorizations', {
    method: 'POST', body: { case_id: caseId, medical_reason: medicalReason }, antiReplay: true,
  }),
  search: (payload) => {
    const form = new FormData();
    form.append('case_id', payload.caseId);
    form.append('gallery_id', payload.galleryId);
    form.append('authorization_id', payload.authorizationId);
    if (payload.face) form.append('face', payload.face, payload.face.name);
    if (payload.fingerprint) form.append('fingerprint', payload.fingerprint, payload.fingerprint.name);
    return request('/emergencies/search', { method: 'POST', body: form, antiReplay: true, timeoutMs: 60_000 });
  },
  requestSummaryAccess: (caseId, resultId, reason) => request(`/emergencies/${encodeURIComponent(caseId)}/summary-access`, {
    method: 'POST', body: { result_id: resultId, reason }, antiReplay: true,
  }),
  readSummary: (caseId, resultId, grantId) => request(`/emergencies/${encodeURIComponent(caseId)}/summary?result_id=${encodeURIComponent(resultId)}&grant_id=${encodeURIComponent(grantId)}`),
  updateReferenceStatus: (referenceId, status) => request(`/references/${encodeURIComponent(referenceId)}/status`, {
    method: 'PATCH', body: { status }, antiReplay: true,
  }),
  deleteReference: (referenceId) => request(`/references/${encodeURIComponent(referenceId)}`, { method: 'DELETE', antiReplay: true }),
  updateStaffStatus: (staffId, status) => request(`/staff/${encodeURIComponent(staffId)}/status`, { method: 'PATCH', body: { status } }),
  auditEvents: () => request('/audit/events'),
};

export function allowedFile(file, allowedTypes, maxBytes = 10 * 1024 * 1024) {
  if (!file) return { ok: true };
  if (!allowedTypes.includes(file.type)) return { ok: false, message: 'Format non accepté. Utilisez un fichier image pris en charge.' };
  if (file.size === 0) return { ok: false, message: 'Le fichier est vide.' };
  if (file.size > maxBytes) return { ok: false, message: 'Le fichier dépasse la limite de 10 Mo.' };
  return { ok: true };
}
