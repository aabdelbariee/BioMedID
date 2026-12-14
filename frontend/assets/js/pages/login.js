import { button, el, field, icon, iconButton, notice, setBusy } from '../components.js';

export function renderLogin({ auth, onLogin, onMfa, onBack, theme }) {
  const root = el('main', { className: 'auth-layout', id: 'main-content' });
  const hero = el('section', { className: 'auth-hero', attrs: { 'aria-label': 'Présentation de BioMed-ID' } }, [
    el('div', { className: 'hero-brand' }, [el('img', { attrs: { src: '/assets/icons/logo.svg', alt: '' } }), 'BioMed-ID']),
    el('div', { className: 'hero-title' }, [
      el('h1', { text: 'Identification biométrique d’urgence' }),
      el('p', { text: 'Espace hospitalier fictif. Toute identité proposée reste à confirmer.' }),
    ]),
    el('div', { className: 'row' }, [icon('graduation-cap', 20), 'Simulation académique']),
  ]);
  const panel = el('section', { className: 'auth-panel' });
  const card = el('div', { className: 'auth-card' });
  const error = auth.error ? notice(auth.error.message, 'error') : null;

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
    code.querySelector('input').inputMode = 'numeric';
    const submit = button('Vérifier et ouvrir la session', { variant: 'primary', type: 'submit' });
    form.append(code, submit, button('Revenir à la connexion', { type: 'button', on: { click: onBack } }));
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      setBusy(submit, true, 'Vérification…');
      const back = form.querySelector('button[type=button]');
      back.disabled = true;
      try { await onMfa(code.querySelector('input').value); } finally { setBusy(submit, false); back.disabled = false; }
    });
    card.append(form);
  } else {
    card.append(
      el('p', { className: 'eyebrow', text: 'Espace professionnel' }),
      el('h2', { text: 'Connexion' }),
      el('p', { className: 'lead', text: 'Connectez-vous avec votre compte de simulation.' }),
      ...(error ? [error] : []),
    );
    const form = el('form', { className: 'stack', attrs: { novalidate: 'novalidate' } });
    const staff = field({ id: 'staff-id', label: 'Identifiant professionnel', required: true, autocomplete: 'username', placeholder: 'STF_doctor', maxLength: 128 });
    const password = field({ id: 'password', label: 'Mot de passe', type: 'password', required: true, autocomplete: 'current-password', maxLength: 1024 });
    const secret = password.querySelector('input');
    const toggle = iconButton('Afficher le mot de passe', 'eye', () => {
      secret.type = secret.type === 'password' ? 'text' : 'password';
      toggle.replaceChildren(icon(secret.type === 'password' ? 'eye' : 'eye-off'));
      toggle.title = secret.type === 'password' ? 'Afficher le mot de passe' : 'Masquer le mot de passe';
      toggle.setAttribute('aria-label', toggle.title);
    });
    password.append(el('div', { className: 'password-control' }, [secret, toggle]));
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
  card.append(el('p', { className: 'auth-footer' }, [icon('lock-keyhole', 15), 'Une actualisation ferme cette session.']));
  panel.append(theme, card);
  root.append(hero, panel);
  return root;
}
