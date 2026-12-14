import { api } from '../api.js';
import { card, el, field, notice, pageHeading, safeCode } from '../components.js';
import { actionForm, control, identifier, row, stack, status, submit, value } from './workflow.js';

function managementForm(root, target, { id, label, choices, update, success }) {
  const action = field({
    id, label, type: 'select', required: true,
    options: [{ value: '', label: 'Choisir une action' }, ...choices],
  });
  const help = el('div', { attrs: { 'aria-live': 'polite' } });
  const output = el('div');
  const apply = submit('Appliquer');
  const selected = () => choices.find((option) => option.value === value(action));
  control(action).addEventListener('change', () => {
    const option = selected();
    output.replaceChildren();
    apply.classList.toggle('button-primary', !option?.irreversible);
    apply.classList.toggle('button-danger', Boolean(option?.irreversible));
    apply.textContent = option?.label || 'Appliquer';
    help.replaceChildren();
    if (option) help.append(notice(option.description, option.irreversible ? 'warning' : 'info'));
  });
  control(target).addEventListener('input', () => output.replaceChildren());
  return actionForm(root, [target, action, help], apply, output, 'Mise à jour…', async () => {
    const option = selected();
    const targetId = value(target);
    if (!option || !window.confirm(option.label + ' « ' + targetId + ' » ?')) return;
    const result = await update(targetId, option.value);
    output.append(stack(notice(success, 'success'), row(safeCode(targetId), status(result.status))));
  });
}

export function renderAdmin({ selection, mode } = {}) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const account = field({
    id: 'admin-staff-id', label: 'Identifiant professionnel', required: true,
    placeholder: 'STF_auditor', maxLength: 128, autocomplete: 'off',
  });
  const reference = identifier('admin-reference-id', 'Identifiant de référence', 'REF_…', { value: selection });
  const accounts = managementForm(root, account, {
    id: 'admin-staff-status', label: 'Accès au service', success: 'Compte mis à jour.',
    choices: [
      { value: 'active', label: 'Réactiver le compte', description: 'Le professionnel pourra de nouveau se connecter.' },
      { value: 'suspended', label: 'Suspendre le compte', description: 'Les prochaines requêtes de ce compte seront refusées.' },
    ],
    update: api.updateStaffStatus,
  });
  const references = managementForm(root, reference, {
    id: 'admin-reference-status', label: 'Cycle de vie', success: 'Référence mise à jour.',
    choices: [
      { value: 'active', label: 'Réactiver la référence', description: 'Une référence suspendue peut participer de nouveau aux recherches.' },
      { value: 'suspended', label: 'Suspendre la référence', description: 'Exclut temporairement la référence des recherches.' },
      { value: 'revoked', label: 'Révoquer la référence', description: 'La référence ne pourra plus être réactivée.', irreversible: true },
      { value: 'deleted', label: 'Supprimer la référence', description: 'Le gabarit chiffré sera effacé définitivement.', irreversible: true },
    ],
    update: (id, next) => next === 'deleted' ? api.deleteReference(id) : api.updateReferenceStatus(id, next),
  });
  const sections = [
    card('Comptes du personnel', 'Gérez l’accès des professionnels à BioMed-ID.', accounts, { icon: 'users' }),
    card('Références biométriques', 'Utilisez l’identifiant fourni lors de l’enrôlement.', references, { icon: 'fingerprint' }),
  ];
  if (mode === 'existing') sections.reverse();
  root.append(
    pageHeading('Administration', 'Gestion des accès', 'Vérifiez la cible et les effets de chaque modification avant de confirmer.'),
    el('div', { className: 'grid grid-2' }, sections),
  );
  return root;
}
