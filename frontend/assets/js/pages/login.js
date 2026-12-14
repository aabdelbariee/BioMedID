import { button, el, field, notice, setBusy } from '../components.js';

export function renderLogin({ auth, onLogin, onMfa, onBack }) {
  const root = el('main', { className: 'auth-layout', id: 'main-content' });
  const hero = el('section', { className: 'auth-hero', attrs: { 'aria-label': 'Présentation de BioMed-ID' } }, [
    el('div', { className: 'hero-brand' }, [el('img', { attrs: { src: '/assets/icons/logo.svg', alt: '' } }), 'BioMed-ID']),
    el('h1', { text: 'Décider avec confiance, dans l’urgence.' }),
    el('p', { text: 'Une interface académique pour orchestrer l’identification biométrique d’un patient fictif, avec autorisations, traçabilité et identité toujours non confirmée.' }),
    el('ul', { className: 'hero-points' }, [
      el('li', { text: 'Authentification renforcée par TOTP' }),
      el('li', { text: 'Accès séparés selon les cinq rôles' }),
      el('li', { text: 'Aucun gabarit biométrique dans le navigateur' }),
    ]),
  ]);
  const panel = el('section', { className: 'auth-panel' });
  const card = el('div', { className: 'auth-card' });
  const error = auth.error ? notice(auth.error.message, 'error', 'Connexion impossible') : null;

  if (auth.phase === 'mfa') {
    card.append(
      el('p', { className: 'eyebrow', text: 'Étape 2 sur 2' }),
      el('h2', { text: 'Vérifier le code TOTP' }),
      el('p', { className: 'lead', text: 'Saisissez le code à six chiffres fourni par votre application d’authentification. Il est utilisé une seule fois.' }),
      ...(error ? [error] : []),
    );
    const form = el('form', { className: 'stack', attrs: { novalidate: 'novalidate' } });
    const code = field({ id: 'mfa-code', label: 'Code de vérification', type: 'text', required: true, autocomplete: 'one-time-code', pattern: '\\d{6}', minLength: 6, maxLength: 6, hint: '6 chiffres · ne partagez jamais ce code', value: '' });
    code.querySelector('input').classList.add('mfa-code');
    const submit = button('Vérifier et ouvrir la session', { variant: 'primary', type: 'submit' });
    form.append(code, submit, button('Revenir à la connexion', { type: 'button', on: { click: onBack } }));
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      setBusy(submit, true, 'Vérification…');
      try { await onMfa(code.querySelector('input').value); } finally { setBusy(submit, false); }
    });
    card.append(form);
  } else {
    card.append(
      el('p', { className: 'eyebrow', text: 'Accès sécurisé' }),
      el('h2', { text: 'Ouvrir une session' }),
      el('p', { className: 'lead', text: 'Utilisez un compte fictif autorisé par l’administrateur de la démonstration.' }),
      ...(error ? [error] : []),
    );
    const form = el('form', { className: 'stack', attrs: { novalidate: 'novalidate' } });
    const staff = field({ id: 'staff-id', label: 'Identifiant professionnel', required: true, autocomplete: 'username', placeholder: 'STF_doctor', maxLength: 128 });
    const password = field({ id: 'password', label: 'Mot de passe', type: 'password', required: true, autocomplete: 'current-password', maxLength: 1024 });
    const submit = button('Continuer vers le TOTP', { variant: 'primary', type: 'submit' });
    form.append(staff, password, submit);
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      setBusy(submit, true, 'Vérification…');
      try { await onLogin(staff.querySelector('input').value, password.querySelector('input').value); } finally { setBusy(submit, false); }
    });
    card.append(form);
  }
  card.append(el('p', { className: 'auth-footer', text: 'Les jetons restent en mémoire uniquement. Un rechargement de page ferme la session locale.' }));
  panel.append(card);
  root.append(hero, panel);
  return root;
}
