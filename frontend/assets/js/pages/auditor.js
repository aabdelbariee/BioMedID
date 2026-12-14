import { api } from '../api.js';
import { academicBanner, button, card, el, emptyState, field, formatDate, notice, pageHeading, safeCode, setBusy, statusPill, table } from '../components.js';

const ACTIONS = [
  { value: '', label: 'Toutes les actions' },
  { value: 'login_success', label: 'Connexion réussie' },
  { value: 'login_failure', label: 'Échec de connexion' },
  { value: 'mfa_success', label: 'MFA validée' },
  { value: 'authorization_created', label: 'Autorisation créée' },
  { value: 'search_performed', label: 'Recherche effectuée' },
  { value: 'search_refused', label: 'Recherche refusée' },
  { value: 'summary_access_granted', label: 'Accès résumé accordé' },
  { value: 'summary_accessed', label: 'Résumé consulté' },
  { value: 'enrollment', label: 'Enrôlement' },
  { value: 'access_denied', label: 'Accès refusé' },
  { value: 'replay_blocked', label: 'Rejeu bloqué' },
];

export function renderAuditor() {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const state = { events: [], loaded: false };
  root.append(academicBanner(), pageHeading('Journal d’audit', 'Traçabilité expurgée', 'Consultez les événements autorisés par le serveur. Les champs biométriques, secrets et données médicales ne sont jamais présents dans ce flux.'));
  const feedback = el('div', { className: 'stack-sm', attrs: { 'aria-live': 'polite' } });
  function showFeedback(message, type = 'info', title = '') { feedback.replaceChildren(message ? notice(message, type, title) : el('span')); }

  const filters = el('div', { className: 'form-grid' });
  const action = field({ id: 'audit-action', label: 'Action', type: 'select', options: ACTIONS });
  const outcome = field({ id: 'audit-outcome', label: 'Résultat', type: 'select', options: [{ value: '', label: 'Tous les résultats' }, { value: 'success', label: 'Succès' }, { value: 'failure', label: 'Échec' }, { value: 'denied', label: 'Refusé' }, { value: 'blocked', label: 'Bloqué' }] });
  const caseFilter = field({ id: 'audit-case', label: 'Cas ou identifiant', placeholder: 'CASE_…', maxLength: 128 });
  const dateFilter = field({ id: 'audit-date', label: 'Depuis le', type: 'date' });
  const loadButton = button('Charger les événements', { variant: 'primary', type: 'button' });
  filters.append(action, outcome, caseFilter, dateFilter, el('div', { className: 'form-actions' }, [loadButton]));
  const eventsRegion = el('div', { className: 'stack' }, [emptyState('Chargez le journal pour afficher les événements expurgés.')]);

  function filteredEvents() {
    const actionValue = action.querySelector('select').value;
    const outcomeValue = outcome.querySelector('select').value;
    const caseValue = caseFilter.querySelector('input').value.trim().toLowerCase();
    const sinceValue = dateFilter.querySelector('input').value;
    const since = sinceValue ? new Date(`${sinceValue}T00:00:00`).getTime() : null;
    return state.events.filter((event) => {
      if (actionValue && event.action !== actionValue) return false;
      if (outcomeValue && event.outcome !== outcomeValue) return false;
      if (caseValue && ![event.case_id, event.object_ref, event.authorization_id].some((item) => String(item || '').toLowerCase().includes(caseValue))) return false;
      if (since !== null && new Date(event.timestamp).getTime() < since) return false;
      return true;
    });
  }
  function renderEvents() {
    const rows = filteredEvents().map((event) => [
      formatDate(event.timestamp),
      event.action,
      event.role,
      event.actor,
      statusPill(event.outcome, event.outcome === 'success' ? 'success' : ['denied', 'blocked'].includes(event.outcome) ? 'danger' : 'warning'),
      event.case_id ? safeCode(event.case_id) : '—',
      event.reason_code || '—',
    ]);
    eventsRegion.replaceChildren(table(['Date', 'Action', 'Rôle', 'Acteur', 'Résultat', 'Cas', 'Motif'], rows, 'Aucun événement ne correspond aux filtres.'));
  }
  [action, outcome, caseFilter, dateFilter].forEach((control) => control.addEventListener('input', () => { if (state.loaded) renderEvents(); }));
  loadButton.addEventListener('click', async () => {
    setBusy(loadButton, true, 'Lecture…');
    try {
      const response = await api.auditEvents();
      state.events = Array.isArray(response?.events) ? response.events : [];
      state.loaded = true;
      renderEvents();
      showFeedback(`${state.events.length} événement(s) expurgé(s) reçus du backend.`, 'success', 'Journal chargé');
    } catch (error) { showFeedback(error.message, 'error', 'Journal inaccessible'); }
    finally { setBusy(loadButton, false); }
  });

  root.append(feedback, card('Filtres', 'La recherche s’effectue dans les événements déjà autorisés par le serveur', filters, { icon: '⌕' }), el('div', { className: 'section-gap' }, [card('Événements', 'Aucun HMAC interne n’est exposé par cette API', el('div', { className: 'stack' }, [notice('L’intégrité de la chaîne HMAC est vérifiée côté serveur. La présente route ne fournit pas de preuve cryptographique interne au navigateur.', 'info', 'Intégrité côté serveur'), eventsRegion]), { icon: '▤' })]));
  return root;
}
