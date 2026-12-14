import { el, icon, iconButton } from './components.js';
import { navigate } from './router.js';

function modal(title) {
  const dialog = el('dialog', { className: 'dialog', attrs: { 'aria-labelledby': 'dialog-title' } });
  dialog.append(el('div', { className: 'dialog-title' }, [
    el('h2', { id: 'dialog-title', text: title }),
    iconButton('Fermer', 'x', () => dialog.close()),
  ]));
  dialog.addEventListener('close', () => dialog.remove(), { once: true });
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog && (event.clientX < dialog.getBoundingClientRect().left ||
      event.clientX > dialog.getBoundingClientRect().right || event.clientY < dialog.getBoundingClientRect().top ||
      event.clientY > dialog.getBoundingClientRect().bottom)) dialog.close();
  });
  document.querySelector('.app-shell').append(dialog);
  return dialog;
}

const lookups = {
  doctor: ['Consulter le cas', 'medecin', 'cas'],
  emergency_agent: ['Charger le cas', 'cas', 'cas'],
  enrollment_agent: ['Charger le patient', 'patients', 'patient'],
  admin: ['Préparer la référence', 'references', 'référence'],
  auditor: ['Filtrer le journal', 'audit', 'cas'],
};
const normal = (s) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export function openSearch(profile, role) {
  const dialog = modal('Recherche rapide');
  const [verb, view, noun] = lookups[role];
  const input = el('input', { attrs: {
    type: 'search', autocomplete: 'off', 'aria-label': 'Page ou identifiant de ' + noun,
    placeholder: 'Page ou identifiant…', maxlength: 128,
  } });
  const choices = el('div', { className: 'choices' });
  function render() {
    const term = input.value.trim();
    const items = profile.routes.filter(([, label]) => normal(label).includes(normal(term)));
    if (/^[a-zA-Z0-9][a-zA-Z0-9_.:-]*$/.test(term)) {
      items.push([view, verb + ' « ' + term + ' »', 'search', '', term]);
    }
    choices.replaceChildren(...items.map(([key, label, symbol, , selection]) =>
      el('button', { className: 'choice', on: { click: () => {
        dialog.close();
        navigate(key, selection);
      } } }, [icon(symbol), label, icon('arrow-right', 16)])));
    if (!items.length) choices.append(el('p', { className: 'lead', text: 'Aucune page trouvée. Vérifiez la saisie.' }));
  }
  input.addEventListener('input', render);
  dialog.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && event.target === input) {
      event.preventDefault();
      choices.querySelector('button')?.click();
    }
    if (!['ArrowDown', 'ArrowUp'].includes(event.key)) return;
    event.preventDefault();
    const options = [input, ...choices.children].filter((item) => item.tabIndex >= 0);
    const index = options.indexOf(document.activeElement);
    options[(index + (event.key === 'ArrowDown' ? 1 : -1) + options.length) % options.length].focus();
  });
  dialog.append(el('div', { className: 'search-control' }, [icon('search'), input]), choices);
  render();
  dialog.showModal();
  input.focus();
}

export function openHelp(profile) {
  const dialog = modal('Aide et raccourcis');
  const sections = [
    [profile.group, 'Utilisez la recherche rapide pour accéder à une page ou saisir un identifiant. Les actions restent limitées à votre rôle.'],
    ['Lire les indicateurs', 'Les totaux couvrent 7 ou 30 jours civils UTC, aujourd’hui inclus. La variation compare la période précédente, en nombre d’opérations. Les états actuels sont indépendants du filtre.'],
    ['Explorer le graphique', 'Survolez ou touchez une journée. Au clavier, utilisez les flèches pour changer de date et Échap pour fermer le détail. Passez au tableau pour lire les valeurs exactes.'],
    ['Simulation académique', 'Données fictives uniquement. Toute identité candidate reste non confirmée. Ce prototype ne convient pas à un usage clinique.'],
  ];
  for (const [title, detail] of sections) {
    dialog.append(el('h3', { text: title }), el('p', { className: 'lead', text: detail }));
  }
  dialog.append(el('div', { className: 'row' }, [el('kbd', { text: 'Ctrl / ⌘ + K' }), 'Recherche rapide']));
  dialog.showModal();
}
