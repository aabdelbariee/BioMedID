import { el, icon, iconButton } from './components.js';
import { clearSession, currentAuth, signOut, startLogin, subscribe, verifyMfa } from './auth.js';
import { currentRoute, navigate, profileFor, pushRoute } from './router.js';
import { openHelp, openSearch } from './commands.js';
import { renderLogin } from './pages/login.js';
import { renderHome } from './pages/home.js';
import { renderEnrollment } from './pages/enrollment.js';
import { renderEmergency } from './pages/emergency.js';
import { renderDoctor } from './pages/doctor.js';
import { renderAdmin } from './pages/admin.js';
import { renderAuditor } from './pages/auditor.js';

const app = document.getElementById('app');
const screens = {
  enrollment_agent: renderEnrollment, emergency_agent: renderEmergency,
  doctor: renderDoctor, admin: renderAdmin, auditor: renderAuditor,
};
const compact = matchMedia('(max-width: 960px)');
let minimized = false;
let pageScope;
let preferences = {};

function themeButton() {
  function paint() {
    const dark = document.documentElement.dataset.theme === 'dark';
    toggle.replaceChildren(icon(dark ? 'sun' : 'moon', 19));
    toggle.setAttribute('aria-pressed', String(dark));
    toggle.title = dark ? 'Passer en mode clair' : 'Passer en mode sombre';
  }
  const toggle = iconButton('Changer de thème', 'moon', () => {
    const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('biomed-theme', theme); } catch { /* Préférence facultative. */ }
    paint();
  });
  paint();
  return toggle;
}

function navButton(label, symbol, click, active = false) {
  return el('button', {
    className: 'nav-link', attrs: { title: label, 'aria-label': label, 'aria-current': active ? 'page' : undefined },
    on: { click },
  }, [icon(symbol, 19), el('span', { text: label })]);
}

function renderShell(actor, selection, signal) {
  const profile = profileFor(actor.role);
  const [route, title, , mode] = currentRoute(profile);
  document.title = title + ' · BioMed-ID';
  const shell = el('div', { className: 'app-shell' });
  const label = (text) => el('p', { className: 'nav-label', text });
  const links = new Map();
  function link([key, text, symbol]) {
    const item = navButton(text, symbol, () => navigate(key), key === route);
    links.set(key, item);
    return item;
  }
  // Les deux onglets partagent un formulaire. Conserver sa saisie au changement d’onglet.
  function onModeChange(existing) {
    const [key, label] = profile.entries[Number(existing)];
    pushRoute(key);
    document.title = label + ' · BioMed-ID';
    for (const node of links.values()) node.removeAttribute('aria-current');
    links.get(key).setAttribute('aria-current', 'page');
  }
  const sidebar = el('nav', { className: 'sidebar', id: 'menu', attrs: { 'aria-label': 'Navigation principale' } }, [
    el('a', { className: 'brand', attrs: { href: '#accueil', 'aria-label': 'BioMed-ID · Vue d’ensemble' },
      on: { click: closeDrawer } }, [
      el('img', { attrs: { src: '/assets/icons/logo.svg', alt: '' } }), el('span', { text: 'BioMed-ID' }),
    ]),
    el('div', { className: 'hospital', attrs: { title: actor.hospital_id } }, [
      icon('hospital', 20), el('div', {}, [el('small', { text: 'Établissement' }), el('strong', { text: actor.hospital_id })]),
    ]),
    label('Général'), ...profile.routes.slice(0, 2).map(link),
    label(profile.group), ...profile.entries.map(link),
    el('div', { className: 'spacer' }),
    navButton('Aide et raccourcis', 'circle-help', () => { closeDrawer(); openHelp(profile); }),
    navButton('Se déconnecter', 'log-out', signOut),
    el('div', { className: 'session-note', attrs: { title: 'Double authentification validée' } }, [
      icon('shield-check', 19), el('span', { text: 'Session sécurisée' }),
    ]),
  ]);
  const drawer = el('dialog', { className: 'drawer', attrs: { 'aria-label': 'Menu' } });
  const trigger = iconButton('Menu principal', 'panel-left', () => {
    if (compact.matches) {
      drawer.showModal();
      trigger.setAttribute('aria-expanded', 'true');
    } else {
      minimized = !minimized;
      adapt();
    }
  });
  trigger.setAttribute('aria-controls', 'menu');
  function closeDrawer() { if (drawer.open) drawer.close(); }
  function adapt() {
    closeDrawer();
    shell.classList.toggle('minimized', !compact.matches && minimized);
    trigger.setAttribute('aria-expanded', String(!compact.matches && !minimized));
    if (compact.matches) drawer.append(sidebar);
    else shell.prepend(sidebar);
  }
  drawer.addEventListener('close', () => trigger.setAttribute('aria-expanded', 'false'));
  drawer.addEventListener('click', (event) => { if (event.target === drawer) closeDrawer(); });
  drawer.append(iconButton('Fermer le menu', 'x', closeDrawer));
  compact.addEventListener('change', adapt, { signal });
  const initials = actor.staff_id.replace(/^(STF|STAFF)_/i, '').slice(0, 2).toUpperCase();
  const topbar = el('header', { className: 'topbar' }, [
    trigger,
    el('button', { className: 'search-button', attrs: { 'aria-keyshortcuts': 'Control+k Meta+k' },
      on: { click: () => openSearch(profile, actor.role) } }, [
      icon('search'), el('span', { text: 'Recherche rapide' }),
      el('kbd', { text: /Mac/.test(navigator.platform) ? '⌘ K' : 'Ctrl K' }),
    ]),
    el('div', { className: 'spacer' }),
    el('span', { className: 'simulation', attrs: { title: 'Simulation académique · Usage clinique exclu' } }, [
      icon('graduation-cap', 17), 'Simulation', el('span', { text: 'académique' }),
    ]),
    themeButton(),
    el('div', { className: 'actor', attrs: { title: actor.staff_id + ' · ' + profile.label } }, [
      el('span', { className: 'avatar', attrs: { 'aria-hidden': true }, text: initials }),
      el('div', { className: 'actor-info' }, [el('strong', { text: actor.staff_id }), el('small', { text: profile.label })]),
    ]),
  ]);

  const options = { actor, profile, selection, mode, onModeChange, signal, preferences, historyOnly: route === 'activite' };
  const page = ['accueil', 'activite'].includes(route) ? renderHome(options) : screens[actor.role](options);
  page.tabIndex = -1;
  shell.append(drawer, topbar, el('main', { className: 'content' }, [page]));
  adapt();
  if (route === 'references') queueMicrotask(() => page.querySelector('#admin-reference-id')?.focus());
  return shell;
}

function render(auth, selection = '') {
  pageScope?.abort();
  pageScope = new AbortController();
  if (auth.phase === 'authenticated') {
    app.replaceChildren(renderShell(auth.actor, selection, pageScope.signal));
    document.getElementById('main-content').focus({ preventScroll: true });
  } else {
    preferences = {};
    if (location.hash) history.replaceState(null, '', location.pathname);
    document.title = 'Connexion · BioMed-ID';
    app.replaceChildren(renderLogin({
      auth, onLogin: startLogin, onMfa: verifyMfa, onBack: () => clearSession(), theme: themeButton(),
    }));
    app.querySelector('main').tabIndex = -1;
    if (auth.phase === 'mfa' || auth.error) app.querySelector('input').focus();
  }
  window.scrollTo(0, 0);
}

let theme;
try { theme = localStorage.getItem('biomed-theme'); } catch { /* Accès désactivé. */ }
document.documentElement.dataset.theme = theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
document.querySelector('.skip-link').addEventListener('click', (event) => {
  event.preventDefault();
  document.getElementById('main-content').focus();
});
window.addEventListener('biomed:session-expired', () => clearSession(new Error('Session expirée. Veuillez vous reconnecter.')));
window.addEventListener('biomed:navigate', (event) => render(currentAuth(), event.detail));
window.addEventListener('hashchange', () => {
  if (currentAuth().actor) render(currentAuth());
});
window.addEventListener('keydown', (event) => {
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return;
  const { actor } = currentAuth();
  if (actor && !document.querySelector('dialog[open]')) {
    event.preventDefault();
    openSearch(profileFor(actor.role), actor.role);
  }
});
subscribe(render);
