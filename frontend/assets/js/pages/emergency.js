import { allowedFile, api } from '../api.js';
import { academicBanner, button, card, el, emptyState, field, notice, pageHeading, safeCode, setBusy, statusPill } from '../components.js';

const FACE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const FINGER_TYPES = ['image/tiff', 'image/png', 'image/jpeg'];

const reasonLabels = {
  NO_MODALITY: 'Aucune modalité exploitable n’a été fournie.',
  NO_MODALITY_AVAILABLE: 'Aucune modalité exploitable n’a été fournie.',
  FACE_LOW_QUALITY: 'La qualité faciale est insuffisante : capture à refaire.',
  FINGERPRINT_LOW_QUALITY: 'La qualité de l’empreinte est insuffisante : capture à refaire.',
  WEAK_FACE: 'La qualité faciale est insuffisante : capture à refaire.',
  WEAK_FINGERPRINT: 'La qualité de l’empreinte est insuffisante : capture à refaire.',
  MODALITY_DISAGREEMENT: 'Les modalités disponibles ne concordent pas.',
  AMBIGUOUS: 'Plusieurs candidats sont trop proches pour proposer une décision.',
  NO_CANDIDATE: 'Aucun candidat exploitable dans la galerie autorisée.',
  NO_MATCH: 'Aucun candidat exploitable dans la galerie autorisée.',
  MISSING_MODALITY: 'Une modalité attendue est absente.',
  GALLERY_MISMATCH: 'La galerie ne correspond pas au périmètre du cas.',
};

function validateFile(file, types, label) {
  const result = allowedFile(file, types);
  return result.ok ? null : `${label} : ${result.message}`;
}

function resultView(result) {
  if (!result) return emptyState('Le résultat d’une recherche autorisée apparaîtra ici.', '⌁');
  const candidate = result.decision === 'candidate';
  const title = candidate ? 'Identité candidate non confirmée' : 'Résultat inconclusif';
  const subtitle = candidate
    ? 'La biométrie propose un candidat. Une décision humaine et une seconde autorisation sont indispensables.'
    : (reasonLabels[result.reason_code] || 'Le serveur ne propose aucune identité candidate.');
  const items = [
    [el('span', { className: 'result-item-label', text: 'Cas' }), safeCode(result.case_id)],
    [el('span', { className: 'result-item-label', text: 'Candidat' }), result.candidate_id ? safeCode(result.candidate_id) : 'Aucun'],
    [el('span', { className: 'result-item-label', text: 'Modalités' }), (result.used_modalities || []).join(' + ') || 'Aucune'],
  ];
  if (candidate) {
    const rawScore = typeof result.score === 'number' && Number.isFinite(result.score) ? result.score.toFixed(4) : 'non fourni';
    items.push([el('span', { className: 'result-item-label', text: `Score · ${result.score_type || 'type non précisé'}` }), rawScore]);
  }
  return el('div', { className: `result-banner ${candidate ? 'result-banner-candidate' : 'result-banner-inconclusive'}` }, [
    el('div', { className: 'result-title' }, [statusPill(candidate ? 'Candidat proposé' : 'Inconclusif', candidate ? 'success' : 'warning'), el('h3', { text: title })]),
    el('p', { className: 'card-subtitle', text: subtitle }),
    el('div', { className: 'result-grid' }, items.map(([label, value]) => el('div', { className: 'result-item' }, [label, el('span', { className: 'result-item-value' }, [value])]))) ,
    el('p', { className: 'field-hint', text: `Résultat persistant : ${result.result_id || 'identifiant non fourni'}. Les scores sont des mesures expérimentales, jamais une probabilité d’identité.` }),
  ]);
}

export function renderEmergency() {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const state = { case: null, result: null };
  root.append(
    academicBanner(),
    pageHeading('Poste des urgences', 'Identification autorisée', 'Créez un cas fictif, renseignez l’autorisation médicale délivrée par un médecin, puis transmettez une ou deux captures au backend réel.'),
  );
  const feedback = el('div', { className: 'stack-sm', attrs: { 'aria-live': 'polite' } });
  function showFeedback(message, type = 'info', title = '') { feedback.replaceChildren(message ? notice(message, type, title) : el('span')); }

  const caseForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const gallery = field({ id: 'case-gallery', label: 'Galerie autorisée', required: true, value: 'GAL_DEMO', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const caseId = field({ id: 'case-id', label: 'Identifiant du cas (optionnel)', placeholder: 'CASE_URGENCE_001', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128, hint: 'Laissez vide pour générer un identifiant côté serveur.' });
  const temporary = field({ id: 'case-temporary', label: 'Identité temporaire (optionnelle)', placeholder: 'Patient non communicant', maxLength: 256 });
  const createCaseButton = button('Ouvrir le cas', { variant: 'primary', type: 'submit' });
  caseForm.append(gallery, caseId, temporary, el('div', { className: 'form-actions' }, [createCaseButton]));
  caseForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!caseForm.reportValidity()) return;
    setBusy(createCaseButton, true, 'Ouverture…');
    try {
      const payload = { gallery_id: gallery.querySelector('input').value.trim() || null, case_id: caseId.querySelector('input').value.trim() || null, temporary_identity: temporary.querySelector('input').value.trim() || null };
      state.case = await api.createCase(payload);
      searchCase.querySelector('input').value = state.case.case_id;
      searchGallery.querySelector('input').value = state.case.gallery_id || payload.gallery_id || '';
      showFeedback(`Cas ${state.case.case_id} ouvert.`, 'success', 'Cas prêt');
    } catch (error) { showFeedback(error.message, 'error', 'Ouverture refusée'); }
    finally { setBusy(createCaseButton, false); }
  });

  const lookupCaseForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const lookupCaseId = field({ id: 'lookup-case-id', label: 'Cas existant', required: true, placeholder: 'CASE_…', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const lookupCaseButton = button('Charger le cas', { variant: 'secondary', type: 'submit' });
  const lookupCaseResult = el('div', { className: 'stack' });
  lookupCaseForm.append(lookupCaseId, el('div', { className: 'form-actions' }, [lookupCaseButton]));
  lookupCaseForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!lookupCaseForm.reportValidity()) return;
    setBusy(lookupCaseButton, true, 'Lecture…');
    try {
      state.case = await api.getCase(lookupCaseId.querySelector('input').value.trim());
      searchCase.querySelector('input').value = state.case.case_id;
      searchGallery.querySelector('input').value = state.case.gallery_id || '';
      lookupCaseResult.replaceChildren(notice(`Cas ${state.case.case_id} · état ${state.case.status} · galerie ${state.case.gallery_id || 'non précisée'}.`, 'success', 'Cas chargé'));
      showFeedback('Le cas existant est prêt pour une recherche autorisée.', 'success', 'Métadonnées chargées');
    } catch (error) {
      lookupCaseResult.replaceChildren(notice(error.message, 'error', 'Cas inaccessible'));
      showFeedback(error.message, 'error', 'Lecture refusée');
    } finally { setBusy(lookupCaseButton, false); }
  });

  const searchForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const searchCase = field({ id: 'search-case', label: 'Cas à rechercher', name: 'case_id', required: true, placeholder: 'CASE_…', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const searchGallery = field({ id: 'search-gallery', label: 'Galerie', name: 'gallery_id', required: true, value: 'GAL_DEMO', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const authorization = field({ id: 'search-authorization', label: 'Autorisation médicale', name: 'authorization_id', required: true, placeholder: 'AUTH_…', maxLength: 128 });
  const searchFace = field({ id: 'search-face', label: 'Capture faciale', type: 'file', accept: FACE_TYPES.join(','), hint: 'JPEG, PNG ou WebP · 10 Mo maximum' });
  const searchFingerprint = field({ id: 'search-fingerprint', label: 'Capture d’empreinte', type: 'file', accept: FINGER_TYPES.join(','), hint: 'TIFF, PNG ou JPEG · 10 Mo maximum' });
  const searchButton = button('Lancer la recherche autorisée', { variant: 'primary', type: 'submit' });
  searchForm.append(searchCase, searchGallery, authorization, searchFace, searchFingerprint, el('div', { className: 'form-actions' }, [searchButton]));
  searchForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!searchForm.reportValidity()) return;
    const face = searchFace.querySelector('input').files?.[0] || null;
    const fingerprint = searchFingerprint.querySelector('input').files?.[0] || null;
    if (!face && !fingerprint) { showFeedback('Sélectionnez au moins une modalité.', 'error', 'Capture manquante'); return; }
    const validation = validateFile(face, FACE_TYPES, 'Capture faciale') || validateFile(fingerprint, FINGER_TYPES, 'Capture d’empreinte');
    if (validation) { showFeedback(validation, 'error', 'Fichier refusé'); return; }
    setBusy(searchButton, true, 'Analyse autorisée…');
    try {
      state.result = await api.search({ caseId: searchCase.querySelector('input').value.trim(), galleryId: searchGallery.querySelector('input').value.trim(), authorizationId: authorization.querySelector('input').value.trim(), face, fingerprint });
      resultRegion.replaceChildren(resultView(state.result));
      showFeedback('Le serveur a répondu. Consultez la décision sans l’interpréter comme une confirmation.', 'success', 'Recherche terminée');
      searchFace.querySelector('input').value = '';
      searchFingerprint.querySelector('input').value = '';
    } catch (error) { showFeedback(error.message, 'error', 'Recherche refusée'); }
    finally { setBusy(searchButton, false); }
  });

  const resultRegion = el('div', { className: 'stack', attrs: { 'aria-live': 'polite' } }, [resultView(null)]);
  root.append(feedback, el('div', { className: 'grid grid-2 section-gap' }, [
    card('1 · Ouvrir ou sélectionner un cas', 'Périmètre hospitalier fictif', el('div', { className: 'stack' }, [caseForm, lookupCaseForm, lookupCaseResult]), { icon: '＋' }),
    card('2 · Rechercher', 'Anti-rejeu et autorisation vérifiés côté serveur', el('div', { className: 'stack' }, [notice('Statut local : autorisation médicale requise. Seul le serveur peut la délivrer, la consommer et la refuser.', 'info', 'Autorisation à fournir'), searchForm, notice('Aucun mode chimérique expérimental n’est activé par cette interface.', 'warning', 'Démonstration contrôlée')]), { icon: '⌁' }),
  ]), el('div', { className: 'section-gap' }, [card('Décision biométrique', 'Aucun score n’est affiché comme probabilité', resultRegion, { icon: '◈' })]));
  return root;
}
