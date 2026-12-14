import assert from 'node:assert/strict';
import { access, readFile } from 'node:fs/promises';
import test from 'node:test';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { curve, scaleFor } from '../assets/js/chart.js';
import { profileFor } from '../assets/js/router.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (relative) => readFile(join(root, relative), 'utf8');

test('les modules et pages de la Mission 06 sont présents', async () => {
  const files = [
    'index.html',
    'assets/css/styles.css',
    'assets/css/themes.css',
    'assets/css/dashboard.css',
    'assets/fonts/inter.woff2',
    'assets/icons/sprite.svg',
    'assets/icons/signal.svg',
    'assets/js/chart.js',
    'assets/js/commands.js',
    'assets/js/pages/home.js',
    'assets/js/pages/workflow.js',
    'assets/js/api.js',
    'assets/js/auth.js',
    'assets/js/router.js',
    'assets/js/components.js',
    'assets/js/main.js',
    'assets/js/pages/login.js',
    'assets/js/pages/enrollment.js',
    'assets/js/pages/emergency.js',
    'assets/js/pages/doctor.js',
    'assets/js/pages/admin.js',
    'assets/js/pages/auditor.js',
  ];
  await Promise.all(files.map((file) => access(join(root, file))));
});

test('le client utilise les contrats multipart et anti-rejeu réels', async () => {
  const source = await read('assets/js/api.js');
  assert.match(source, /FormData/);
  assert.match(source, /X-Request-Id/);
  assert.match(source, /X-Timestamp/);
  assert.match(source, /\/emergencies\/search/);
  assert.match(source, /requestSummaryAccess/);
  assert.match(source, /REQUEST_TIMEOUT/);
});

test('les secrets de session ne sont pas persistés par le module auth', async () => {
  const source = await read('assets/js/auth.js');
  assert.doesNotMatch(source, /localStorage|sessionStorage|document\.cookie/);
  assert.match(source, /setAccessToken/);
  assert.match(source, /clearAccessToken/);
});

test('le rendu de résultat conserve la mention non confirmée', async () => {
  const emergency = await read('assets/js/pages/emergency.js');
  const doctor = await read('assets/js/pages/doctor.js');
  assert.match(emergency, /Identité candidate non confirmée/);
  assert.match(doctor, /Identité candidate non confirmée/);
  assert.match(emergency, /score_type/);
  assert.doesNotMatch(emergency, /score.*%/i);
});

test('l’entrée HTML charge uniquement des ressources locales', async () => {
  const html = await read('index.html');
  assert.match(html, /type="module" src="\/assets\/js\/main\.js"/);
  assert.match(html, /lang="fr"/);
  assert.doesNotMatch(html, /http:\/\/|https:\/\//);
});

test('les quatre intervalles de graduation couvrent toute la série en nombres entiers', () => {
  for (const maximum of [0, 1, 2, 4, 5, 29, 32, 37, 40, 41, 1024, 81920, 1000000]) {
    const { step, ceiling } = scaleFor(maximum);
    assert.ok(Number.isInteger(step) && step >= 1);
    assert.equal(ceiling, 4 * step);
    assert.ok(ceiling >= maximum);
  }
});

test('chaque segment de courbe reste entre les deux mesures', () => {
  const path = curve([[0, 20], [10, 50], [20, 0], [30, 0]]);
  assert.equal(path, 'M0 20 C4 20 6 50 10 50 C14 50 16 0 20 0 C24 0 26 0 30 0');
});

test('chaque profil dispose de son action principale et des deux vues communes', () => {
  const expected = {
    enrollment_agent: ['enrolement', 'patients'],
    emergency_agent: ['urgence', 'cas'],
    doctor: ['medecin'],
    admin: ['administration', 'references'],
    auditor: ['audit'],
  };
  for (const [role, entries] of Object.entries(expected)) {
    const { primary, routes } = profileFor(role);
    assert.ok(primary);
    assert.deepEqual(routes.map(([key]) => key), ['accueil', 'activite', ...entries]);
  }
});
