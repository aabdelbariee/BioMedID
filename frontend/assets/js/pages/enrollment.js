import { api } from '../api.js';
import { button, card, checkbox, el, emptyState, notice, pageHeading, safeCode, table } from '../components.js';
import {
  actionForm, captures, control, identifier, recordPicker, row, runAction, stack, status, submit, value,
} from './workflow.js';

export function renderEnrollment({ selection, mode, onModeChange } = {}) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const patient = identifier('enroll-patient-id', 'Identifiant du patient fictif', 'PAT_DEMO_006');
  const lookup = identifier('lookup-patient-id', 'Patient existant', 'PAT_DEMO_001', { value: selection });
  const createFeedback = el('div');
  const lookupFeedback = el('div');
  const panel = stack();
  const references = stack();

  function clearSelection() {
    createFeedback.replaceChildren();
    lookupFeedback.replaceChildren();
    panel.replaceChildren(emptyState('Créez ou sélectionnez un patient actif pour ajouter ses captures.'));
    references.replaceChildren();
  }

  function selectPatient(record, output, label) {
    clearSelection();
    output.replaceChildren(row(el('strong', { text: label }), safeCode(record.patient_id), status(record.status)));
    if (record.status !== 'active') {
      panel.replaceChildren(notice('Seuls les patients actifs peuvent être enrôlés.', 'warning'));
      return;
    }
    const gallery = identifier('enroll-gallery-id', 'Galerie autorisée', 'GAL_DEMO', { value: 'GAL_DEMO' });
    const files = captures('enroll');
    const replace = checkbox({
      id: 'enroll-replace',
      label: 'Remplacer les références existantes pour les modalités envoyées',
    });
    const feedback = el('div');
    const enroll = actionForm(root, [
      row('Patient', safeCode(record.patient_id)), gallery, files.view, replace,
    ], submit('Enrôler les captures'), feedback, 'Enrôlement…', async () => {
      const samples = files.read();
      let response;
      try {
        response = await api.enroll(record.patient_id, {
          ...samples, galleryId: value(gallery), replaceExisting: control(replace).checked,
        });
      } finally {
        files.clear();
        control(replace).checked = false;
      }
      feedback.append(notice('Enrôlement terminé. Les références sont disponibles ci-dessous.', 'success'));
      renderReferences(response);
    });
    panel.replaceChildren(enroll);
  }

  function renderReferences({ patient_id, gallery_id, references: items }) {
    const feedback = el('div');
    const rows = items.map((reference) => {
      const actions = row();
      if (['active', 'suspended'].includes(reference.status)) {
        const active = reference.status === 'active';
        actions.append(transition(active ? 'Suspendre' : 'Réactiver', active ? 'suspended' : 'active'));
        actions.append(transition('Révoquer', 'revoked'));
      } else actions.append('Aucune action');
      function transition(label, next) {
        const trigger = button(label, {
          className: 'button-small', variant: next === 'revoked' ? 'danger' : 'secondary',
        });
        trigger.addEventListener('click', () => {
          if (next === 'revoked' && !window.confirm('Révoquer définitivement ' + reference.reference_id + ' ?')) return;
          runAction(root, trigger, feedback, 'Mise à jour…', async () => {
            Object.assign(reference, await api.updateReferenceStatus(reference.reference_id, next));
            renderReferences({ patient_id, gallery_id, references: items });
            references.prepend(notice('Référence mise à jour.', 'success'));
          });
        });
        return trigger;
      }
      return [
        safeCode(reference.reference_id), reference.modality === 'face' ? 'Visage' : 'Empreinte',
        reference.engine_name + ' ' + reference.engine_version, status(reference.status), actions,
      ];
    });
    references.replaceChildren(card('Dernier enrôlement', patient_id + ' · ' + gallery_id,
      stack(feedback, table(['Référence', 'Modalité', 'Moteur', 'Statut', 'Actions'], rows)),
      { icon: 'list' }));
  }

  const creation = actionForm(root, [patient], submit('Créer le patient'), createFeedback, 'Création…', async () => {
    selectPatient(await api.createPatient({ patient_id: value(patient) }), createFeedback, 'Patient créé');
  });
  const existing = actionForm(root, [lookup], submit('Charger le patient'), lookupFeedback, 'Lecture…', async () => {
    clearSelection();
    selectPatient(await api.getPatient(value(lookup)), lookupFeedback, 'Patient sélectionné');
  });
  const picker = recordPicker(root, {
    labels: ['Nouveau patient', 'Patient existant'], creation, lookup: existing, selection, mode,
    onChange: clearSelection, onModeChange,
  });
  root.append(
    pageHeading('Enrôlement', 'Références biométriques', 'Ajoutez un visage, une empreinte ou les deux à un dossier fictif.'),
    el('div', { className: 'grid grid-2' }, [
      card('Patient', 'Utilisez un identifiant pseudonymisé.', picker, { icon: 'user' }),
      card('Captures', 'Les fichiers sont effacés du formulaire après l’envoi.', panel, { icon: 'fingerprint' }),
    ]),
    el('div', { className: 'section-gap' }, [references]),
  );
  return root;
}
