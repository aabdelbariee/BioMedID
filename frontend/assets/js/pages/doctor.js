import { api } from '../api.js';
import {
  button, card, el, emptyState, field, formatDate, notice, pageHeading, safeCode,
} from '../components.js';
import { isCandidate, resultView } from './emergency.js';
import { actionForm, control, details, identifier, row, runAction, stack, status, submit, value } from './workflow.js';

function searchAuthorization(root, caseId) {
  const reason = field({
    id: 'medical-reason', label: 'Justification médicale', type: 'textarea', required: true, maxLength: 2000,
    placeholder: 'Pourquoi rechercher ce patient fictif ?',
  });
  const output = el('div');
  return actionForm(root, [row('Cas', safeCode(caseId)), reason], submit('Émettre l’autorisation'),
    output, 'Enregistrement…', async () => {
      const result = await api.authorizeSearch(caseId, value(reason));
      control(reason).value = '';
      output.append(stack(
        notice('Transmettez ce code à l’agent des urgences pour une seule recherche.', 'success', 'Autorisation créée'),
        safeCode(result.authorization_id),
      ));
    });
}

function medicalSummary(data) {
  return stack(
    notice('Identité candidate non confirmée', 'warning', 'Résumé médical fictif'),
    details([['Patient', safeCode(data.patient_id)], ['Cas', safeCode(data.case_id)]]),
    el('div', { className: 'grid grid-2' }, [
      ['Notes d’urgence', data.emergency_notes], ['Allergies', data.allergies],
      ['Traitements', data.medications], ['Antécédents', data.conditions],
    ].map(([label, text]) => stack(el('h3', { text: label }), el('p', { text: text || 'Non renseigné' })))),
  );
}

function summaryRequest(root, caseId, resultId) {
  const reason = field({
    id: 'summary-reason', type: 'textarea', label: 'Motif de la seconde décision', required: true,
    maxLength: 1000, placeholder: 'Pourquoi consulter le résumé fictif de ce candidat ?',
  });
  const output = el('div');
  const form = actionForm(root, [reason], submit('Autoriser l’accès au résumé'), output, 'Décision…', async () => {
    const grant = await api.requestSummaryAccess(caseId, resultId, value(reason));
    control(reason).value = '';
    const read = button('Lire le résumé fictif', { variant: 'primary' });
    const close = button('Masquer le résumé');
    const view = el('div');
    const access = stack(notice('Accès accordé pour ce résultat.', 'success'), row(read), view);
    read.addEventListener('click', () => runAction(root, read, view, 'Lecture…', async () => {
      const data = await api.readSummary(caseId, resultId, grant.grant_id);
      access.replaceChildren(medicalSummary(data), row(close));
    }));
    close.addEventListener('click', () => access.replaceWith(form));
    form.replaceWith(access);
    read.focus();
  });
  return form;
}

function reviewResults(root, record) {
  if (!record.results.length) {
    return emptyState('Aucun résultat accessible. Actualisez après une recherche que vous avez autorisée.');
  }
  const result = field({
    id: 'summary-result-id', type: 'select', label: 'Résultat à examiner',
    // L’identifiant complet reste lisible dans la fiche du résultat sélectionné.
    options: record.results.map((entry, index) => ({
      value: entry.result_id, label: formatDate(entry.created_at) + ' · n° ' + (record.results.length - index),
    })),
  });
  const view = stack();
  const refresh = () => {
    const entry = record.results.find((item) => item.result_id === value(result));
    view.replaceChildren(resultView(entry));
    if (isCandidate(entry) && record.status === 'open') {
      view.append(summaryRequest(root, record.case_id, entry.result_id));
    } else {
      view.append(notice('L’accès au résumé exige un cas ouvert et un résultat candidat.', 'info'));
    }
  };
  control(result).addEventListener('change', refresh);
  refresh();
  return stack(result, view);
}

export function renderDoctor({ selection } = {}) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const caseId = identifier('doctor-case-id', 'Identifiant du cas', 'CASE_…', { value: selection });
  const output = el('div');
  const decision = stack();
  const summary = stack();
  const lookup = submit('Consulter le cas');
  function renderResults(record) {
    const reload = button('Actualiser les résultats', { className: 'button-small', icon: 'refresh-cw' });
    const results = stack(reviewResults(root, record));
    reload.addEventListener('click', () => runAction(root, reload, results, 'Actualisation…', async () => {
      const current = await api.reviewCase(record.case_id);
      if (current.status !== 'open') {
        output.replaceChildren(row(status(current.status), safeCode(current.gallery_id)));
        decision.replaceChildren(notice('Le cas a été fermé.', 'warning'));
      }
      results.append(reviewResults(root, current));
    }));
    summary.replaceChildren(row(reload), results);
  }
  function clear() {
    output.replaceChildren();
    decision.replaceChildren(emptyState('Consultez un cas ouvert pour autoriser une recherche.'));
    summary.replaceChildren(emptyState('Les résultats disponibles pour ce cas apparaîtront ici.'));
  }
  clear();
  control(caseId).addEventListener('input', clear);
  const form = actionForm(root, [caseId], lookup, output, 'Lecture…', async () => {
    clear();
    const record = await api.reviewCase(value(caseId));
    output.append(stack(row(status(record.status), safeCode(record.gallery_id)),
      el('p', { className: 'field-hint', text: 'Créé le ' + formatDate(record.created_at) })));
    decision.replaceChildren(record.status === 'open'
      ? searchAuthorization(root, record.case_id)
      : notice('Ce cas est clos. Aucune nouvelle recherche ne peut être autorisée.', 'warning'));
    renderResults(record);
  });
  root.append(
    pageHeading('Médecin', 'Décisions médicales', 'Autorisez la recherche puis examinez le résultat avant toute demande de résumé.'),
    el('div', { className: 'grid grid-2' }, [
      card('Cas d’urgence', 'Utilisez l’identifiant transmis par les urgences.', form, { icon: 'activity' }),
      card('1 · Autoriser la recherche', 'Une autorisation à usage unique par recherche.', decision, { icon: 'shield' }),
    ]),
    el('div', { className: 'section-gap' }, [
      card('2 · Examiner le résultat', 'La consultation du résumé nécessite une justification distincte.',
        summary, { icon: 'file' }),
    ]),
  );
  if (selection) queueMicrotask(() => { if (root.isConnected) form.requestSubmit(); });
  return root;
}
