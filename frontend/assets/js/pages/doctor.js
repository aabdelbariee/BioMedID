import { api } from '../api.js';
import { academicBanner, button, card, el, emptyState, field, notice, pageHeading, safeCode, setBusy, statusPill } from '../components.js';

export function renderDoctor() {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const state = { case: null, authorization: null, grant: null, summary: null };
  root.append(academicBanner(), pageHeading('Espace médecin', 'Décisions médicales séparées', 'Le médecin motive la recherche puis, si le résultat est candidat, décide séparément de l’accès au résumé fictif. Chaque étape est contrôlée par le backend.'));
  const feedback = el('div', { className: 'stack-sm', attrs: { 'aria-live': 'polite' } });
  function showFeedback(message, type = 'info', title = '') { feedback.replaceChildren(message ? notice(message, type, title) : el('span')); }

  const caseForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const caseId = field({ id: 'doctor-case-id', label: 'Identifiant du cas', required: true, placeholder: 'CASE_…', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const caseButton = button('Consulter le cas', { variant: 'secondary', type: 'submit' });
  caseForm.append(caseId, el('div', { className: 'form-actions' }, [caseButton]));
  caseForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!caseForm.reportValidity()) return;
    setBusy(caseButton, true, 'Lecture…');
    try {
      state.case = await api.getCase(caseId.querySelector('input').value.trim());
      caseCardBody.replaceChildren(caseView(state.case));
      showFeedback('Les métadonnées du cas sont accessibles dans votre périmètre.', 'success', 'Cas chargé');
      authorizeCase.querySelector('input').value = state.case.case_id;
      summaryCase.querySelector('input').value = state.case.case_id;
    } catch (error) { showFeedback(error.message, 'error', 'Cas inaccessible'); }
    finally { setBusy(caseButton, false); }
  });
  const caseCardBody = el('div', { className: 'stack' }, [emptyState('Saisissez un identifiant de cas pour lire ses métadonnées.')]);
  function caseView(value) {
    return el('div', { className: 'result-grid' }, [
      ['Cas', value.case_id], ['Galerie', value.gallery_id || 'Non précisée'], ['État', value.status], ['Créé le', value.created_at],
    ].map(([label, text]) => el('div', { className: 'result-item' }, [el('span', { className: 'result-item-label', text: label }), el('span', { className: 'result-item-value', text })])));
  }

  const authorizeForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const authorizeCase = field({ id: 'authorize-case-id', label: 'Cas à autoriser', required: true, placeholder: 'CASE_…', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const medicalReason = field({ id: 'medical-reason', label: 'Justification médicale', type: 'textarea', required: true, maxLength: 2000, placeholder: 'Décrivez le motif de la recherche dans ce cas fictif.' });
  const authorizeButton = button('Émettre l’autorisation', { variant: 'primary', type: 'submit' });
  authorizeForm.append(authorizeCase, medicalReason, el('div', { className: 'form-actions' }, [authorizeButton]));
  authorizeForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!authorizeForm.reportValidity()) return;
    setBusy(authorizeButton, true, 'Enregistrement…');
    try {
      state.authorization = await api.authorizeSearch(authorizeCase.querySelector('input').value.trim(), medicalReason.querySelector('textarea').value.trim());
      authorizationView.replaceChildren(notice(`Autorisation ${state.authorization.authorization_id} créée et utilisable une seule fois par le poste urgence.`, 'success', 'Décision 1 enregistrée'));
      showFeedback('L’autorisation est maintenant disponible pour l’agent des urgences.', 'success', 'Autorisation créée');
    } catch (error) { showFeedback(error.message, 'error', 'Autorisation refusée'); }
    finally { setBusy(authorizeButton, false); }
  });
  const authorizationView = el('div', { className: 'stack' }, [emptyState('Aucune autorisation émise dans cette session.')]);

  const summaryForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const summaryCase = field({ id: 'summary-case-id', label: 'Cas', required: true, placeholder: 'CASE_…', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const resultId = field({ id: 'summary-result-id', label: 'Identifiant du résultat candidat', required: true, placeholder: 'RES_…', maxLength: 128, hint: 'Copiez le result_id renvoyé par la recherche, jamais un identifiant inventé.' });
  const summaryReason = field({ id: 'summary-reason', label: 'Motif de la seconde décision', type: 'textarea', required: true, maxLength: 1000, placeholder: 'Expliquez pourquoi le résumé fictif est nécessaire.' });
  const summaryButton = button('Décider l’accès au résumé', { variant: 'primary', type: 'submit' });
  summaryForm.append(summaryCase, resultId, summaryReason, el('div', { className: 'form-actions' }, [summaryButton]));
  summaryForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!summaryForm.reportValidity()) return;
    setBusy(summaryButton, true, 'Décision…');
    try {
      state.grant = await api.requestSummaryAccess(summaryCase.querySelector('input').value.trim(), resultId.querySelector('input').value.trim(), summaryReason.querySelector('textarea').value.trim());
      summaryView.replaceChildren(notice(`Grant ${state.grant.grant_id} délivré pour le résultat ${state.grant.result_id}.`, 'success', 'Décision 2 enregistrée'), readButton);
      showFeedback('Le grant est lié au résultat stocké et peut être utilisé pour lire le résumé.', 'success', 'Accès conditionnel');
    } catch (error) { showFeedback(error.message, 'error', 'Accès refusé'); }
    finally { setBusy(summaryButton, false); }
  });
  const readButton = button('Lire le résumé fictif autorisé', { variant: 'secondary', on: { click: readSummary } });
  async function readSummary() {
    if (!state.grant) return;
    setBusy(readButton, true, 'Lecture…');
    try {
      state.summary = await api.readSummary(state.grant.case_id, state.grant.result_id, state.grant.grant_id);
      summaryView.replaceChildren(summaryViewContent(state.summary));
      showFeedback('Le résumé fictif a été retourné par le backend après les deux décisions.', 'success', 'Résumé consulté');
    } catch (error) { showFeedback(error.message, 'error', 'Résumé inaccessible'); }
    finally { setBusy(readButton, false); }
  }
  const summaryView = el('div', { className: 'stack' }, [emptyState('Un résumé n’est affiché qu’après une décision candidat et un grant valide.')]);
  function summaryViewContent(value) {
    return el('div', { className: 'stack' }, [
      notice('Identité candidate non confirmée · contenu fictif fourni pour la démonstration uniquement.', 'warning', 'Résumé médical simulé'),
      el('div', { className: 'result-grid' }, [['Patient', value.patient_id], ['Cas', value.case_id], ['Résumé', value.summary_id]].map(([label, text]) => el('div', { className: 'result-item' }, [el('span', { className: 'result-item-label', text: label }), el('span', { className: 'result-item-value' }, [safeCode(text)])]))),
      el('div', { className: 'grid grid-2' }, [
        summaryBlock('Notes d’urgence', value.emergency_notes), summaryBlock('Allergies', value.allergies), summaryBlock('Médications', value.medications), summaryBlock('Antécédents', value.conditions),
      ]),
    ]);
  }
  function summaryBlock(label, text) { return el('div', { className: 'notice' }, [el('strong', { text: label }), el('span', { text: text || 'Non renseigné' })]); }

  root.append(feedback, el('div', { className: 'grid grid-2 section-gap' }, [
    card('Cas d’urgence', 'Lecture des métadonnées autorisées', el('div', { className: 'stack' }, [caseForm, caseCardBody]), { icon: '⌂' }),
    card('Décision 1 · autoriser', 'Justification médicale et anti-rejeu', el('div', { className: 'stack' }, [authorizeForm, authorizationView]), { icon: '✓' }),
  ]), el('div', { className: 'section-gap' }, [card('Décision 2 · résumé', 'Accès lié à un result_id candidat stocké', el('div', { className: 'stack' }, [summaryForm, summaryView]), { icon: '▣' })]));
  return root;
}
