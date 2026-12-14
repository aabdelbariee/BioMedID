import { allowedFile, api } from '../api.js';
import { academicBanner, button, card, checkbox, el, emptyState, field, notice, pageHeading, safeCode, setBusy, statusPill, table } from '../components.js';

const FACE_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const FINGER_TYPES = ['image/tiff', 'image/png', 'image/jpeg'];

function validateFile(file, types, label) {
  const result = allowedFile(file, types);
  return result.ok ? null : `${label} : ${result.message}`;
}

export function renderEnrollment({ actor }) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const state = { patient: null, enrollment: null, message: null, references: [] };
  root.append(
    academicBanner(),
    pageHeading('Espace enrôlement', 'Références biométriques', 'Créez un patient fictif puis enrôlez uniquement les modalités autorisées par le serveur. Les fichiers sont envoyés en mémoire et ne sont jamais affichés comme données biométriques.'),
  );

  const feedback = el('div', { className: 'stack-sm', attrs: { 'aria-live': 'polite' } });
  function showFeedback(message, type = 'info', title = '') {
    feedback.replaceChildren(message ? notice(message, type, title) : el('span'));
  }

  const createForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const patientId = field({ id: 'enroll-patient-id', label: 'Identifiant du patient fictif', required: true, placeholder: 'PAT_DEMO_006', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128, hint: 'L’identifiant est pseudonymisé et limité au périmètre de l’hôpital.' });
  const createButton = button('Créer le patient', { variant: 'primary', type: 'submit' });
  createForm.append(patientId, el('div', { className: 'form-actions' }, [createButton]));
  createForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!createForm.reportValidity()) return;
    setBusy(createButton, true, 'Création…');
    try {
      const result = await api.createPatient({ patient_id: patientId.querySelector('input').value.trim() });
      state.patient = result;
      state.message = null;
      showFeedback(`Patient ${result.patient_id} créé dans ${result.hospital_id}.`, 'success', 'Patient prêt');
      enrollPatient.querySelector('input[name="patient_id"]').value = result.patient_id;
    } catch (error) {
      showFeedback(error.message, 'error', 'Création refusée');
    } finally { setBusy(createButton, false); }
  });

  const lookupForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const lookupId = field({ id: 'lookup-patient-id', label: 'Patient existant', required: true, placeholder: 'PAT_DEMO_001', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const lookupButton = button('Charger les métadonnées', { variant: 'secondary', type: 'submit' });
  const lookupResult = el('div', { className: 'stack' });
  lookupForm.append(lookupId, el('div', { className: 'form-actions' }, [lookupButton]));
  lookupForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!lookupForm.reportValidity()) return;
    setBusy(lookupButton, true, 'Lecture…');
    try {
      const result = await api.getPatient(lookupId.querySelector('input').value.trim());
      state.patient = result;
      enrollPatient.querySelector('input[name="patient_id"]').value = result.patient_id;
      lookupResult.replaceChildren(notice(`Patient ${result.patient_id} · état ${result.status} · hôpital ${result.hospital_id}.`, 'success', 'Patient chargé'));
      showFeedback('Le patient existant peut maintenant être utilisé dans le formulaire d’enrôlement.', 'success', 'Métadonnées chargées');
    } catch (error) {
      lookupResult.replaceChildren(notice(error.message, 'error', 'Patient inaccessible'));
      showFeedback(error.message, 'error', 'Lecture refusée');
    } finally { setBusy(lookupButton, false); }
  });

  const enrollForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const enrollPatient = field({ id: 'enroll-target-patient', name: 'patient_id', label: 'Patient à enrôler', required: true, placeholder: 'PAT_DEMO_006', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const gallery = field({ id: 'enroll-gallery-id', label: 'Galerie autorisée', required: true, value: 'GAL_DEMO', pattern: '[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', maxLength: 128 });
  const face = field({ id: 'enroll-face', label: 'Capture faciale', type: 'file', accept: FACE_TYPES.join(','), hint: 'JPEG, PNG ou WebP · 10 Mo maximum' });
  const fingerprint = field({ id: 'enroll-fingerprint', label: 'Capture d’empreinte', type: 'file', accept: FINGER_TYPES.join(','), hint: 'TIFF, PNG ou JPEG · 10 Mo maximum' });
  const replace = checkbox({ id: 'enroll-replace', label: 'Remplacer les références existantes de cette modalité', hint: 'Le remplacement reste transactionnel côté serveur.' });
  const enrollButton = button('Enrôler les captures', { variant: 'primary', type: 'submit' });
  enrollForm.append(enrollPatient, gallery, face, fingerprint, replace, el('div', { className: 'form-actions' }, [enrollButton]));
  enrollForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!enrollForm.reportValidity()) return;
    const faceFile = face.querySelector('input').files?.[0] || null;
    const fingerprintFile = fingerprint.querySelector('input').files?.[0] || null;
    if (!faceFile && !fingerprintFile) {
      showFeedback('Sélectionnez au moins une modalité.', 'error', 'Capture manquante');
      return;
    }
    const validation = validateFile(faceFile, FACE_TYPES, 'Capture faciale') || validateFile(fingerprintFile, FINGER_TYPES, 'Capture d’empreinte');
    if (validation) {
      showFeedback(validation, 'error', 'Fichier refusé');
      return;
    }
    setBusy(enrollButton, true, 'Transmission sécurisée…');
    try {
      const result = await api.enroll(enrollPatient.querySelector('input').value.trim(), {
        galleryId: gallery.querySelector('input').value.trim(),
        face: faceFile,
        fingerprint: fingerprintFile,
        replaceExisting: replace.querySelector('input').checked,
      });
      state.enrollment = result;
      state.references = result.references || [];
      showFeedback(`Enrôlement terminé pour ${result.patient_id}. Aucune biométrie brute n’est retournée par l’API.`, 'success', 'Références créées');
      renderReferences();
      enrollForm.reset();
      enrollPatient.querySelector('input').value = result.patient_id;
      gallery.querySelector('input').value = result.gallery_id;
    } catch (error) {
      showFeedback(error.message, 'error', 'Enrôlement refusé');
    } finally { setBusy(enrollButton, false); }
  });

  const referencesBody = el('div', { className: 'stack' }, [emptyState('Les métadonnées apparaîtront après un enrôlement réussi.')]);
  function renderReferences() {
    referencesBody.replaceChildren();
    if (!state.references.length) {
      referencesBody.append(emptyState('Les métadonnées apparaîtront après un enrôlement réussi.'));
      return;
    }
    const rows = state.references.map((reference) => {
      const actions = el('div', { className: 'row' });
      if (reference.status === 'active') actions.append(button('Suspendre', { className: 'button-small', on: { click: () => updateReference(reference, 'suspended') } }));
      if (reference.status === 'suspended') actions.append(button('Réactiver', { className: 'button-small', on: { click: () => updateReference(reference, 'active') } }));
      if (reference.status !== 'deleted') actions.append(button('Révoquer', { className: 'button-small button-danger', on: { click: () => updateReference(reference, 'revoked') } }));
      return [safeCode(reference.reference_id), reference.modality, `${reference.engine_name} ${reference.engine_version}`, statusPill(reference.status, reference.status === 'active' ? 'success' : reference.status === 'suspended' ? 'warning' : 'danger'), actions];
    });
    referencesBody.append(table(['Référence', 'Modalité', 'Moteur', 'État', 'Action'], rows, 'Aucune référence.'));
  }
  async function updateReference(reference, status) {
    if (status === 'revoked' && !window.confirm('Révoquer cette référence ? Cette transition est irréversible pour la recherche.')) return;
    try {
      const result = await api.updateReferenceStatus(reference.reference_id, status);
      Object.assign(reference, result);
      showFeedback(`Référence ${reference.reference_id} : état ${reference.status}.`, 'success', 'Cycle de vie mis à jour');
      renderReferences();
    } catch (error) { showFeedback(error.message, 'error', 'Transition refusée'); }
  }

  root.append(feedback, el('div', { className: 'grid grid-2 section-gap' }, [
    card('1 · Créer ou sélectionner', 'Identité fictive uniquement', el('div', { className: 'stack' }, [createForm, lookupForm, lookupResult]), { icon: '＋' }),
    card('2 · Enrôler les modalités', 'Le backend extrait et chiffre côté serveur', enrollForm, { icon: '⌁' }),
  ]), el('div', { className: 'section-gap' }, [card('Références autorisées', 'Métadonnées publiques uniquement · aucun gabarit ni ciphertext', referencesBody, { icon: '▦' })]));
  return root;
}
