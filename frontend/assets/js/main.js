import { clear, el, icon, notice } from './components.js';
import { clearSession, currentAuth, signOut, startLogin, subscribe, verifyMfa } from './auth.js';
import { currentRoute, navigate, onRouteChange, registerRoutes, startRouter } from './router.js';
import { renderLogin } from './pages/login.js';
import { renderHome } from './pages/home.js';
import { renderEnrollment } from './pages/enrollment.js';
import { renderEmergency } from './pages/emergency.js';
import { renderDoctor } from './pages/doctor.js';
import { renderAdmin } from './pages/admin.js';
import { renderAuditor } from './pages/auditor.js';

const app = document.getElementById('app');
const roleLabels = {
  enrollment_agent: 'Agent d’enrôlement',
  emergency_agent: 'Agent des urgences',
  doctor: 'Médecin',
  admin: 'Administrateur',
  auditor: 'Auditeur',
};
const roleRoutes = {
  enrollment_agent: ['accueil', 'enrolement'],
  emergency_agent: ['accueil', 'urgence'],
  doctor: ['accueil', 'medecin'],
  admin: ['accueil', 'administration'],
  auditor: ['accueil', 'audit'],
};
const routeMeta = {
  accueil: { label: 'Vue d’ensemble', symbol: '⌂' },
  enrolement: { label: 'Enrôlement', symbol: '＋' },
  urgence: { label: 'Poste urgence', symbol: '✚' },
  medecin: { label: 'Espace médecin', symbol: '✦' },
  administration: { label: 'Administration', symbol: '◎' },
  audit: { label: 'Journal d’audit', symbol: '▤' },
};

registerRoutes({ accueil: {}, enrolement: {}, urgence: {}, medecin: {}, administration: {}, audit: {} });

function applyTheme(theme) {
  const resolved = theme === 'dark' ? 'dark' : 'light';
  document.documentElement.dataset.theme = resolved;
  try { localStorage.setItem('biomed-theme', resolved); } catch { /* Préférence non critique. */ }
}

function initialTheme() {
  try {
    const stored = localStorage.getItem('biomed-theme');
    if (stored === 'dark' || stored === 'light') return stored;
  } catch { /* Navigateur sans stockage : thème clair. */ }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function renderShell(auth) {
  const actor = auth.actor;
  const allowed = roleRoutes[actor.role] || ['accueil'];
  let route = currentRoute();
  if (!allowed.includes(route)) route = 'accueil';
  const shell = el('div', { className: 'app-shell' });
  const themeButton = el('button', { className: 'icon-button', text: document.documentElement.dataset.theme === 'dark' ? '☼' : '☾', attrs: { type: 'button', 'aria-label': 'Changer de thème', title: 'Changer de thème' }, on: { click: () => applyTheme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark') } });
  const logoutButton = el('button', { className: 'text-button', text: 'Se déconnecter', attrs: { type: 'button' }, on: { click: () => signOut() } });
  const topbar = el('header', { className: 'topbar' }, [
    el('a', { className: 'brand', attrs: { href: '#accueil', 'aria-label': 'BioMed-ID · vue d’ensemble' } }, [el('img', { attrs: { src: '/assets/icons/logo.svg', alt: '' } }), el('span', { className: 'brand-copy' }, [el('span', { className: 'brand-name', text: 'BioMed-ID' }), el('span', { className: 'brand-tagline', text: 'Confiance numérique' })])]),
    el('span', { className: 'topbar-spacer' }),
    el('div', { className: 'actor-chip' }, [el('span', { className: 'actor-dot', attrs: { 'aria-hidden': 'true' } }), el('span', {}, [el('strong', { text: actor.staff_id }), ` · ${roleLabels[actor.role] || actor.role}`])]),
    themeButton,
    logoutButton,
  ]);
  const navLinks = allowed.map((name) => {
    const meta = routeMeta[name];
    return el('li', {}, [el('a', { className: 'nav-link', attrs: { href: `#${name}`, 'aria-current': route === name ? 'page' : undefined } }, [icon(meta.symbol), el('span', { text: meta.label })])]);
  });
  const sidebar = el('aside', { className: 'sidebar', attrs: { 'aria-label': 'Navigation principale' } }, [
    el('p', { className: 'nav-label', text: 'Mon espace' }),
    el('ul', { className: 'nav-list' }, navLinks),
    el('p', { className: 'sidebar-note', text: 'Accès accordé par le serveur · MFA active · périmètre hospitalier contrôlé à chaque requête.' }),
  ]);
  const page = {
    accueil: () => renderHome({ actor, navigate }),
    enrolement: () => renderEnrollment({ actor }),
    urgence: () => renderEmergency({ actor }),
    medecin: () => renderDoctor({ actor }),
    administration: () => renderAdmin({ actor }),
    audit: () => renderAuditor({ actor }),
  }[route]();
  const content = el('main', { className: 'content' }, [page]);
  shell.append(topbar, el('div', { className: 'workspace' }, [sidebar, content]));
  return shell;
}

function render(auth = currentAuth()) {
  clear(app);
  if (auth.phase === 'signed_out') {
    app.append(renderLogin({
      auth,
      onLogin: startLogin,
      onMfa: verifyMfa,
      onBack: clearSession,
    }));
    return;
  }
  if (auth.phase === 'mfa') {
    app.append(renderLogin({ auth, onLogin: startLogin, onMfa: verifyMfa, onBack: clearSession }));
    return;
  }
  if (!auth.actor) {
    app.append(notice('État de session incohérent. Reconnectez-vous.', 'error', 'Session indisponible'));
    return;
  }
  app.append(renderShell(auth));
}

applyTheme(initialTheme());
subscribe(render);
onRouteChange(() => render());
window.addEventListener('biomed:session-expired', () => {
  clearSession();
});
startRouter();
