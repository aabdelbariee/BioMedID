import { api } from '../api.js';
import { academicBanner, button, card, el, field, notice, pageHeading, safeCode, setBusy, statusPill } from '../components.js';

export function renderAdmin() {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  root.append(academicBanner(), pageHeading('Administration', 'Gouvernance des accès', 'Gérez uniquement les états explicitement exposés par l’API. Les données médicales et les gabarits biométriques restent hors de votre périmètre.'));
  const feedback = el('div', { className: 'stack-sm', attrs: { 'aria-live': 'polite' } });
  function showFeedback(message, type = 'info', title = '') { feedback.replaceChildren(message ? notice(message, type, title) : el('span')); }

  const accountForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const staff = field({ id: 'admin-staff-id', label: 'Compte professionnel', required: true, placeholder: 'STF_auditor', maxLength: 128 });
  const status = field({ id: 'admin-staff-status', label: 'Nouvel état', type: 'select', value: 'active', options: [{ value: 'active', label: 'Actif' }, { value: 'suspended', label: 'Suspendu' }] });
  const accountButton = button('Mettre à jour le compte', { variant: 'primary', type: 'submit' });
  accountForm.append(staff, status, el('div', { className: 'form-actions' }, [accountButton]));
  accountForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!accountForm.reportValidity()) return;
    setBusy(accountButton, true, 'Mise à jour…');
    try {
      const result = await api.updateStaffStatus(staff.querySelector('input').value.trim(), status.querySelector('select').value);
      accountResult.replaceChildren(notice(`Compte ${result.staff_id} : ${result.status}.`, 'success', 'État mis à jour'));
      showFeedback('La modification a été acceptée par la règle RBAC administrateur.', 'success', 'Opération terminée');
    } catch (error) { showFeedback(error.message, 'error', 'Opération refusée'); }
    finally { setBusy(accountButton, false); }
  });
  const accountResult = el('div', { className: 'stack' });

  const referenceForm = el('form', { className: 'form-grid', attrs: { novalidate: 'novalidate' } });
  const referenceId = field({ id: 'admin-reference-id', label: 'Référence biométrique', required: true, placeholder: 'REF_…', maxLength: 128, hint: 'Utilisez une référence retournée par un enrôlement autorisé ; aucun gabarit n’est demandé.' });
  const referenceStatus = field({ id: 'admin-reference-status', label: 'Transition', type: 'select', value: 'suspended', options: [{ value: 'active', label: 'Réactiver' }, { value: 'suspended', label: 'Suspendre' }, { value: 'revoked', label: 'Révoquer' }, { value: 'deleted', label: 'Supprimer' }] });
  const referenceButton = button('Appliquer la transition', { variant: 'primary', type: 'submit' });
  referenceForm.append(referenceId, referenceStatus, el('div', { className: 'form-actions' }, [referenceButton]));
  referenceForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!referenceForm.reportValidity()) return;
    const nextStatus = referenceStatus.querySelector('select').value;
    if (['revoked', 'deleted'].includes(nextStatus) && !window.confirm(`Confirmer la transition « ${nextStatus} » ?`)) return;
    setBusy(referenceButton, true, 'Transition…');
    try {
      const result = await api.updateReferenceStatus(referenceId.querySelector('input').value.trim(), nextStatus);
      referenceResult.replaceChildren(notice(`Référence ${result.reference_id || referenceId.querySelector('input').value} : ${result.status || nextStatus}.`, 'success', 'Cycle de vie mis à jour'));
      showFeedback('La transition est journalisée et la référence n’est pas exposée au moteur si elle n’est plus active.', 'success', 'Opération terminée');
    } catch (error) { showFeedback(error.message, 'error', 'Transition refusée'); }
    finally { setBusy(referenceButton, false); }
  });
  const referenceResult = el('div', { className: 'stack' });

  root.append(feedback, el('div', { className: 'grid grid-2 section-gap' }, [
    card('Comptes', 'Activation ou suspension uniquement', el('div', { className: 'stack' }, [accountForm, accountResult, notice('La suspension n’expose pas le motif et le statut est revérifié à chaque requête par l’API.', 'info', 'Contrôle serveur obligatoire')]), { icon: '◎' }),
    card('Références', 'Cycle de vie contrôlé et anti-rejeu', el('div', { className: 'stack' }, [referenceForm, referenceResult, notice('Aucune image, clé, ciphertext ou donnée médicale n’est consultable depuis ce poste.', 'warning', 'Périmètre limité')]), { icon: '⌁' }),
  ]));
  return root;
}
