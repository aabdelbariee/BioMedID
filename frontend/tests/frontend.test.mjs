import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { access } from 'node:fs/promises';
import test from 'node:test';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const read = (relative) => readFile(join(root, relative), 'utf8');

test('les modules et pages de la Mission 06 sont présents', async () => {
  const files = [
    'index.html',
    'assets/css/styles.css',
    'assets/css/themes.css',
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
