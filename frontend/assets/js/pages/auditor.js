import { api } from '../api.js';
import {
  button, card, el, field, formatDate, loading, notice, pageHeading, safeCode, setBusy, statusPill, table,
} from '../components.js';
import { control, row, stack, value } from './workflow.js';

const ACTIONS = {
  login_success: 'Mot de passe validé', login_failure: 'Échec de connexion',
  mfa_success: 'MFA validée', mfa_failure: 'Échec MFA', account_locked: 'Verrouillage du compte',
  account_suspended: 'Suspension du compte', account_reactivated: 'Réactivation du compte',
  session_revoked: 'Déconnexion', authorization_created: 'Autorisation créée',
  authorization_refused: 'Autorisation refusée', authorization_expired: 'Autorisation expirée',
  authorization_consumed: 'Autorisation utilisée', search_performed: 'Recherche effectuée',
  search_refused: 'Recherche refusée', summary_access_granted: 'Accès au résumé accordé',
  summary_accessed: 'Résumé consulté', summary_access_refused: 'Accès au résumé refusé',
  case_created: 'Ouverture du cas', case_closed: 'Clôture du cas', enrollment: 'Enrôlement',
  reference_suspended: 'Suspension de référence', reference_reactivated: 'Réactivation de référence',
  reference_revoked: 'Révocation de référence', reference_deleted: 'Suppression de référence',
  access_denied: 'Accès refusé', replay_blocked: 'Rejeu bloqué', error: 'Erreur',
};
const OUTCOMES = {
  success: 'Succès', failure: 'Échec', denied: 'Accès refusé', blocked: 'Bloqué', refused: 'Refusé',
  locked: 'Verrouillé', revoked: 'Révoqué', candidate: 'Candidat non confirmé',
  password_ok: 'MFA en attente', inconclusive: 'Inconclusif', unknown: 'Inconnu',
};
const ROLES = {
  admin: 'Administration', doctor: 'Médecin', auditor: 'Audit',
  enrollment_agent: 'Enrôlement', emergency_agent: 'Urgences', unknown: 'Inconnu',
};
const PAGE_SIZE = 12;

function fillOptions(element, values, labels) {
  const select = control(element);
  const previous = select.value;
  const items = [...new Set(values)].sort((a, b) => (labels[a] || a).localeCompare(labels[b] || b, 'fr'));
  select.replaceChildren(select.options[0], ...items.map((item) =>
    el('option', { text: labels[item] || item, attrs: { value: item } })));
  if (items.includes(previous)) select.value = previous;
}

function eventRow(event) {
  const tone = event.outcome === 'success' ? 'success'
    : ['failure', 'blocked', 'denied', 'refused', 'locked'].includes(event.outcome) ? 'danger'
      : event.outcome === 'password_ok' ? 'info' : 'warning';
  const role = ROLES[event.role] || event.role;
  return [
    formatDate(event.timestamp),
    el('div', { className: 'stack-sm' }, [
      ACTIONS[event.action] || event.action,
      event.reason_code && el('span', { className: 'field-hint', text: event.reason_code }),
    ]),
    el('div', { className: 'stack-sm' }, [
      event.actor === 'unknown' ? 'Inconnu' : event.actor,
      el('span', { className: 'field-hint', text: role }),
    ]),
    statusPill(OUTCOMES[event.outcome] || event.outcome, tone),
    event.case_id || event.object_ref ? safeCode(event.case_id || event.object_ref) : '—',
  ];
}

export function renderAuditor({ selection } = {}) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const refresh = button('Actualiser', { variant: 'primary', icon: 'refresh-cw' });
  const reset = button('Réinitialiser les filtres', { className: 'button-small' });
  const query = field({
    id: 'audit-case', label: 'Recherche', type: 'search', placeholder: 'Cas, acteur, référence…',
    maxLength: 128, value: selection, autocomplete: 'off',
  });
  const action = field({
    id: 'audit-action', label: 'Action', type: 'select', options: [{ value: '', label: 'Toutes les actions' }],
  });
  const outcome = field({
    id: 'audit-outcome', label: 'Résultat', type: 'select', options: [{ value: '', label: 'Tous les résultats' }],
  });
  const start = field({ id: 'audit-date', label: 'Du', type: 'date' });
  const end = field({ id: 'audit-end', label: 'Au', type: 'date' });
  const filters = el('div', { className: 'audit-filters' }, [query, action, outcome, start, end]);
  const integrity = el('div');
  const region = el('div');
  const count = el('span', { className: 'field-hint', attrs: { role: 'status' } });
  const previous = button('Précédent', { className: 'button-small', icon: 'chevron-left' });
  const next = button('Suivant', { className: 'button-small', icon: 'chevron-right' });
  const pager = el('div', { className: 'workflow-tools' }, [count, row(previous, next)]);
  const sort = button('Plus récents en premier', { className: 'button-small' });
  let events = null;
  let matches = [];
  let newest = true;
  let page = 0;

  function renderPage() {
    const offset = page * PAGE_SIZE;
    const visible = matches.slice(offset, offset + PAGE_SIZE);
    previous.disabled = !page;
    next.disabled = offset + PAGE_SIZE >= matches.length;
    pager.hidden = !matches.length;
    count.textContent = (offset + 1) + '–' + (offset + visible.length) + ' sur ' + matches.length;
    region.replaceChildren(table(
      ['Date et heure', 'Action', 'Acteur', 'Résultat', 'Cas ou objet'], visible.map(eventRow),
      events.length ? 'Aucun événement ne correspond aux filtres.' : 'Le journal est vide.',
    ));
  }

  function filterEvents() {
    if (!events) return;
    const from = value(start);
    const to = value(end);
    if (from && to && from > to) {
      pager.hidden = true;
      region.replaceChildren(notice('La date de début doit précéder ou égaler la date de fin.', 'error'));
      return;
    }
    const lower = from ? Date.parse(from + 'T00:00:00') : -Infinity;
    const upper = to ? Date.parse(to + 'T23:59:59.999') : Infinity;
    const term = value(query).toLowerCase();
    const selectedAction = value(action);
    const selectedOutcome = value(outcome);
    matches = events.filter((item) => {
      if (item.time < lower || item.time > upper) return false;
      if (selectedAction && item.action !== selectedAction) return false;
      if (selectedOutcome && item.outcome !== selectedOutcome) return false;
      return !term || [item.case_id, item.actor, item.object_ref, item.authorization_id, item.reason_code]
        .some((entry) => entry?.toLowerCase().includes(term));
    });
    if (!newest) matches.reverse();
    page = 0;
    renderPage();
  }

  async function loadEvents() {
    setBusy(refresh, true, 'Actualisation…');
    pager.hidden = true;
    events = null;
    matches = [];
    integrity.replaceChildren();
    region.replaceChildren(loading('Chargement du journal…'));
    try {
      const response = await api.auditEvents();
      events = response.events.map((event) => ({ ...event, time: Date.parse(event.timestamp) }))
        .sort((a, b) => b.time - a.time || b.event_id - a.event_id);
      fillOptions(action, events.map((item) => item.action), ACTIONS);
      fillOptions(outcome, events.map((item) => item.outcome), OUTCOMES);
      if (typeof response.integrity === 'boolean') {
        integrity.append(response.integrity
          ? statusPill('Chaîne d’audit vérifiée', 'success')
          : notice('Le contrôle d’intégrité du journal a échoué.', 'error'));
      }
      filterEvents();
    } catch (error) {
      events = null;
      region.replaceChildren(notice(error.message, 'error', 'Journal indisponible'));
    } finally {
      setBusy(refresh, false);
    }
  }

  filters.addEventListener('input', filterEvents);
  refresh.addEventListener('click', loadEvents);
  previous.addEventListener('click', () => { page -= 1; renderPage(); });
  next.addEventListener('click', () => { page += 1; renderPage(); });
  sort.addEventListener('click', () => {
    newest = !newest;
    sort.textContent = newest ? 'Plus récents en premier' : 'Plus anciens en premier';
    filterEvents();
  });
  reset.addEventListener('click', () => {
    for (const wrapper of [query, action, outcome, start, end]) control(wrapper).value = '';
    filterEvents();
    control(query).focus();
  });
  root.append(
    pageHeading('Audit', 'Journal d’activité', 'Consultez les événements autorisés en heure locale.', [refresh]),
    card('Filtres', '', stack(filters, row(reset)), { icon: 'filter' }),
    el('div', { className: 'section-gap' }, [
      card('Événements', '', stack(el('div', { className: 'workflow-tools' }, [integrity, sort]), region, pager),
        { icon: 'list' }),
    ]),
  );
  loadEvents();
  return root;
}
