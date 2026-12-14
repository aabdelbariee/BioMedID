import { api } from '../api.js';
import {
  button, card, el, emptyState, field, formatDate, notice, pageHeading, safeCode, statusPill,
} from '../components.js';
import {
  actionForm, captures, control, details, identifier, recordPicker, row, runAction, stack, status, submit, value,
} from './workflow.js';

const reasons = {
  NO_MODALITY: 'Aucune modalité exploitable. Reprenez au moins une capture.',
  NO_MODALITY_AVAILABLE: 'Aucune modalité exploitable. Reprenez au moins une capture.',
  MISSING_MODALITY: 'Une des modalités attendues est absente.',
  FACE_LOW_QUALITY: 'Qualité insuffisante. Reprenez la capture faciale.',
  FINGERPRINT_LOW_QUALITY: 'Qualité insuffisante. Reprenez l’empreinte.',
  WEAK_FACE: 'Similarité faciale insuffisante. Vérifiez la capture du visage.',
  WEAK_FINGERPRINT: 'Similarité insuffisante. Vérifiez la capture de l’empreinte.',
  MODALITY_DISAGREEMENT: 'Le visage et l’empreinte désignent des candidats différents.',
  AMBIGUOUS_MATCH: 'Les meilleurs scores sont trop proches pour distinguer un candidat.',
  NO_MATCH: 'Aucune correspondance suffisante dans cette galerie.',
  GALLERY_MISMATCH: 'Les deux modalités ne couvrent pas les mêmes patients.',
  CALIBRATION_UNAVAILABLE: 'Calibration indisponible pour cette combinaison de modalités.',
};

export function isCandidate(result) {
  return result.decision === 'candidate' && result.identity_status === 'unconfirmed' && Boolean(result.candidate_id);
}

export function resultView(result) {
  const candidate = isCandidate(result);
  const modes = { face_only: 'Visage seul', fingerprint_only: 'Empreinte seule', multimodal: 'Visage et empreinte' };
  const items = [
    ['Résultat', safeCode(result.result_id)],
    ['Modalités', modes[result.internal_mode || result.mode] || 'Aucune'],
  ];
  if (candidate) {
    items.push(['Candidat', safeCode(result.candidate_id)]);
    if (Number.isFinite(result.score)) {
      items.push(['Score · ' + (result.score_type || 'type non fourni'), result.score.toLocaleString('fr-FR', {
        maximumFractionDigits: 6,
      })]);
    }
  }
  const message = candidate
    ? 'Le score mesure une similarité. Il ne donne pas la probabilité que cette identité soit correcte.'
    : reasons[result.reason_code] || 'Aucune identité ne peut être proposée.';
  return el('div', { className: 'result-banner ' + (candidate ? 'result-banner-candidate' : 'result-banner-inconclusive') }, [
    el('h3', { text: candidate ? 'Identité candidate non confirmée' : 'Résultat inconclusif' }),
    el('p', { className: 'card-subtitle', text: message }),
    details(items),
  ]);
}

function authorizationStatus(record) {
  const labels = {
    active: 'Autorisation disponible', consumed: 'Autorisation utilisée', expired: 'Autorisation expirée',
    none: 'Autorisation requise',
  };
  const active = record.authorization_status === 'active';
  return row(
    statusPill(labels[record.authorization_status] || labels.none, active ? 'success' : 'warning'),
    active && record.authorization_expires_at && el('span', {
      className: 'field-hint', text: 'Expire le ' + formatDate(record.authorization_expires_at),
    }),
  );
}

export function renderEmergency({ selection, mode, onModeChange } = {}) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const gallery = identifier('case-gallery', 'Galerie autorisée', 'GAL_DEMO', { value: 'GAL_DEMO' });
  const caseId = identifier('case-id', 'Identifiant du cas', 'Généré si vide', { required: false });
  const temporary = field({
    id: 'case-temporary', label: 'Identité temporaire', placeholder: 'Facultatif', maxLength: 256,
  });
  const lookup = identifier('lookup-case-id', 'Cas existant', 'CASE_…', { value: selection });
  const createFeedback = el('div');
  const lookupFeedback = el('div');
  const search = stack();

  function clearSelection() {
    lookupFeedback.replaceChildren();
    createFeedback.replaceChildren();
    search.replaceChildren(emptyState('Ouvrez ou chargez un cas pour accéder à la recherche.'));
  }

  function selectCase(record, output) {
    clearSelection();
    output.replaceChildren(row(safeCode(record.case_id), status(record.status)), el('p', {
      className: 'field-hint', text: 'Créé le ' + formatDate(record.created_at),
    }));
    if (record.status !== 'open') {
      search.replaceChildren(notice('La recherche est réservée aux cas ouverts.', 'warning'));
      return;
    }
    const authStatus = stack(authorizationStatus(record));
    const refresh = button('Actualiser le statut', { className: 'button-small', icon: 'refresh-cw' });
    refresh.addEventListener('click', () => runAction(root, refresh, authStatus, 'Actualisation…', async () => {
      const current = await api.getCase(record.case_id);
      if (current.status !== 'open' || current.gallery_id !== record.gallery_id) {
        selectCase(current, output);
        return;
      }
      authStatus.append(authorizationStatus(current));
    }));
    const authorization = identifier('search-authorization', 'Autorisation médicale', 'AUTH_…', {
      hint: 'Saisissez le code à usage unique fourni par le médecin.',
    });
    const searchGallery = identifier('search-gallery', 'Galerie', 'GAL_DEMO', { value: record.gallery_id || '' });
    const files = captures('search');
    const feedback = el('div', { attrs: { 'aria-live': 'polite' } });
    const form = actionForm(root, [
      row('Cas', safeCode(record.case_id)),
      record.gallery_id ? row('Galerie', safeCode(record.gallery_id)) : searchGallery,
      el('div', { className: 'workflow-tools' }, [authStatus, refresh]), authorization, files.view,
    ], submit('Lancer la recherche'), feedback, 'Analyse en cours…', async () => {
      const samples = files.read();
      const authorizationId = value(authorization);
      let result;
      try {
        result = await api.search({
          ...samples, caseId: record.case_id, galleryId: record.gallery_id || value(searchGallery), authorizationId,
        });
      } catch (error) {
        authStatus.replaceChildren(notice('Vérifiez le statut de l’autorisation avant de réessayer.', 'warning'));
        throw error;
      } finally {
        files.clear();
        control(authorization).value = '';
      }
      authStatus.replaceChildren(statusPill('Autorisation utilisée', 'warning'));
      feedback.append(resultView(result));
    });
    search.replaceChildren(form);
  }

  const creation = actionForm(root, [gallery, caseId, temporary], submit('Ouvrir le cas'), createFeedback,
    'Ouverture…', async () => {
      const record = await api.createCase({
        gallery_id: value(gallery), case_id: value(caseId) || null, temporary_identity: value(temporary) || null,
      });
      control(lookup).value = record.case_id;
      selectCase(record, createFeedback);
    });
  const existing = actionForm(root, [lookup], submit('Charger le cas'), lookupFeedback, 'Lecture…', async () => {
    clearSelection();
    selectCase(await api.getCase(value(lookup)), lookupFeedback);
  });
  const picker = recordPicker(root, {
    labels: ['Nouveau cas', 'Cas existant'], creation, lookup: existing, selection, mode,
    onChange: clearSelection, onModeChange,
  });
  root.append(
    pageHeading('Urgences', 'Identification d’urgence', 'Chaque recherche nécessite une autorisation médicale distincte.'),
    el('div', { className: 'grid grid-2' }, [
      card('Cas d’urgence', 'Communiquez l’identifiant du cas au médecin.', picker, { icon: 'activity' }),
      card('Recherche biométrique', 'Ajoutez une ou deux captures. Les essais chimériques restent expérimentaux.',
        search, { icon: 'search' }),
    ]),
  );
  return root;
}
