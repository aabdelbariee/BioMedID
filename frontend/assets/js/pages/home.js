import { api } from '../api.js';
import { activityChart } from '../chart.js';
import { button, el, emptyState, icon, iconButton, loading, notice, statusPill } from '../components.js';
import { navigate } from '../router.js';

const symbols = {
  patients: 'user-plus', references: 'fingerprint', active_patients: 'users', active_references: 'shield-check',
  cases: 'clipboard-plus', searches: 'scan-search', open_cases: 'folder-open', available_authorizations: 'shield-check',
  authorizations: 'shield-check', grants: 'file-check', active_authorizations: 'key-round', active_grants: 'folder-heart',
  updated_references: 'refresh-cw', active_staff: 'user-round-check', suspended_staff: 'user-round-x',
  events: 'activity', successful_events: 'circle-check', denied_events: 'shield-alert', failures: 'circle-alert',
};
const number = new Intl.NumberFormat('fr-FR');
const clock = new Intl.DateTimeFormat('fr-FR', { hour: '2-digit', minute: '2-digit' });
const date = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' });
const scopes = { personal: 'Mes décisions', audit: 'Journal global', hospital: 'Activité de l’établissement' };

function metricView(metric, days) {
  const { key, label, value, previous_value: previous, period } = metric;
  const delta = value - previous;
  const comparison = period
    ? [el('span', {
        className: 'delta ' + (delta ? 'changed' : ''),
        attrs: { title: 'Période précédente · ' + number.format(previous) },
      }, [delta === 0 ? null : icon(delta > 0 ? 'arrow-up-right' : 'arrow-down-right', 15),
        new Intl.NumberFormat('fr-FR', { signDisplay: 'exceptZero' }).format(delta)]),
      'vs ' + days + ' j précédents']
    : [icon('clock-3', 14), 'À cet instant'];
  return el('div', { className: 'card metric' }, [
    el('div', { className: 'metric-top' }, [
      el('span', { className: 'metric-symbol' }, [icon(symbols[key] || 'activity', 19)]),
      el('h2', { text: label }),
    ]),
    el('strong', { text: number.format(value) }),
    el('div', { className: 'comparison' }, comparison),
  ]);
}

function serviceCard(signal) {
  const area = el('section', { className: 'card services' });
  const banner = el('div', { className: 'service-banner' }, [el('h2', { text: 'État du système' })]);
  const summary = el('div', { attrs: { role: 'status' } }, [loading('Vérification…')]);
  banner.append(summary);
  const fields = el('div', { className: 'services-list' });
  function service(name, symbol, status, tone) {
    return el('div', { className: 'service-item' }, [icon(symbol, 17), name, statusPill(status, tone)]);
  }
  area.append(banner, fields);
  api.health(signal).then((data) => {
    const apiOk = data.status === 'ok', dbOk = data.database === 'ok';
    summary.replaceChildren(statusPill(apiOk && dbOk ? 'Services en ligne' : 'Service dégradé',
      apiOk && dbOk ? 'success' : 'warning'));
    fields.replaceChildren(
      service('API', 'server', apiOk ? 'En ligne' : 'Indisponible', apiOk ? 'success' : 'warning'),
      service('Base de données', 'database', dbOk ? 'Connectée' : 'Indisponible', dbOk ? 'success' : 'warning'),
      service('Biométrie', 'fingerprint', data.biometrics === 'lazy' ? 'À la demande' : 'Non vérifiée', 'info'),
    );
  }).catch(() => {
    summary.replaceChildren(statusPill('État inconnu', 'warning'));
    fields.replaceChildren(notice('Impossible de vérifier les services.', 'warning'));
  });
  return area;
}

function recentView(data, profile, historyOnly, filters) {
  const section = el('section', { className: 'card recent' });
  const list = el('div', { className: 'recent-list' });
  const inputs = el('div', { className: 'row' });
  const reference = el('input', { attrs: {
    type: 'search', placeholder: 'Filtrer l’activité…', 'aria-label': 'Filtrer l’activité', autocomplete: 'off',
  } });
  const state = el('select', { attrs: { 'aria-label': 'État' } }, [
    el('option', { attrs: { value: '' }, text: 'Tous les états' }),
    ...[...new Set(data.recent.map((item) => item.status))].map((text) => el('option', { text })),
  ]);
  reference.value = filters.term;
  if ([...state.options].some((item) => item.value === filters.status)) state.value = filters.status;
  if (historyOnly) inputs.append(reference, state);
  else inputs.append(el('button', { className: 'inline-action', on: { click: () => navigate('activite') } },
    ['Explorer', icon('arrow-right', 16)]));

  function renderRows() {
    filters.term = reference.value;
    filters.status = state.value;
    const term = filters.term.trim().toLowerCase();
    const rows = data.recent.filter((r) => (!state.value || r.status === state.value)
      && [r.action, r.reference].some((s) => s?.toLowerCase().includes(term))).slice(0, historyOnly ? 8 : 4);
    list.replaceChildren();
    if (!rows.length) {
      list.append(emptyState(data.recent.length ? 'Aucune activité pour ces filtres.' : 'Aucune activité sur cette période.'));
      return;
    }
    for (const item of rows) {
      const { target, action, reference: ref, status, tone } = item;
      const route = profile.entries.find((e) => e[3] === 'existing') || profile.entries[0];
      const stamp = new Date(item.timestamp);
      const link = target && ref;
      const line = el(link ? 'button' : 'div', {
        className: 'recent-row',
        attrs: { title: link ? 'Ouvrir ' + ref : undefined },
        on: link ? { click: () => navigate(route[0], ref) } : {},
      }, [
        el('span', { className: 'event-icon' }, [icon({ case: 'clipboard-list', patient: 'user-round',
          reference: 'fingerprint' }[target] || 'activity', 17)]),
        el('strong', { text: action }), el('span', { className: 'event-ref', text: ref || '—' }),
        el('time', { attrs: { datetime: item.timestamp }, text: date.format(stamp) + ' · ' + clock.format(stamp) }),
        statusPill(status, tone), link && icon('chevron-right', 16),
      ]);
      list.append(line);
    }
  }
  inputs.addEventListener('input', renderRows);
  const title = historyOnly ? 'Dernières opérations' : 'Activité récente';
  section.append(el('div', { className: 'panel-heading' }, [el('h2', { text: title }), inputs]),
    el('div', { className: 'recent-row columns' },
      ['', 'Action', 'Identifiant', 'Date et heure', 'État'].map((text) => el('span', { text }))), list);
  renderRows();
  return section;
}

export function renderHome({ profile, preferences, signal, historyOnly }) {
  const root = el('div', { className: 'content-inner overview', id: 'main-content' });
  const output = el('div', { className: 'overview-content' });
  const info = el('p', { className: 'lead', attrs: { role: 'status' } });
  const period = el('select', { attrs: { 'aria-label': 'Période' } }, [7, 30].map((n) =>
    el('option', { attrs: { value: n }, text: n + ' derniers jours' })));
  period.value = preferences.days || 7;
  period.addEventListener('change', load);
  const refresh = iconButton('Actualiser', 'refresh-cw', load, 'refresh');
  const primary = button(profile.primary, {
    variant: 'primary', icon: ['enrolement', 'urgence'].includes(profile.entries[0][0]) ? 'plus' : profile.entries[0][2],
    on: { click: () => navigate(profile.entries[0][0]) },
  });
  root.append(el('div', { className: 'overview-heading' }, [
    el('div', {}, [el('h1', { text: historyOnly ? 'Activité récente' : 'Tableau de bord' }), info]),
    el('div', { className: 'toolbar' }, [
      el('div', { className: 'period' }, [icon('calendar-days', 16), period, icon('chevron-down', 15)]), refresh, primary,
    ]),
  ]), output);
  let request;
  const filters = { term: '', status: '' };
  function extendPeriod() {
    period.value = '30';
    period.focus();
    load();
  }
  signal.addEventListener('abort', () => request?.abort(), { once: true });

  async function load() {
    request?.abort();
    request = new AbortController();
    const current = request.signal;
    const days = Number(period.value);
    if (preferences.days !== days) delete preferences.visibleSeries;
    preferences.days = days;
    info.textContent = 'Actualisation en cours…';
    output.setAttribute('aria-busy', 'true');
    output.inert = true;
    refresh.disabled = true;
    if (!output.children.length) output.append(el('div', { className: 'skeleton' }));
    try {
      const data = await api.overview(preferences.days, current);
      if (current.aborted) return;
      const generated = new Date(data.generated_at);
      info.textContent = scopes[data.scope] + ' · Mis à jour à ' + clock.format(generated);
      output.replaceChildren();
      if (!historyOnly) {
        output.append(
          el('section', { className: 'metrics', attrs: { 'aria-label': 'Indicateurs' } },
            data.metrics.map((m) => metricView(m, data.days))),
          el('div', { className: 'insights' }, [
            activityChart(data, preferences, current, extendPeriod), serviceCard(current),
          ]),
        );
      }
      output.append(recentView(data, profile, historyOnly, filters));
    } catch (error) {
      if (current.aborted) return;
      info.textContent = 'Données indisponibles';
      output.replaceChildren(notice(error.message, 'error', 'Chargement impossible'),
        button('Réessayer', { on: { click: load } }));
    } finally {
      if (!current.aborted) {
        output.removeAttribute('aria-busy');
        output.inert = false;
        refresh.disabled = false;
      }
    }
  }
  load();
  return root;
}
