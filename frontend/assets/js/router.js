// Seules les vues sont inscrites dans l’historique. Les identifiants restent en mémoire.
const common = [
  ['accueil', 'Vue d’ensemble', 'layout-dashboard'],
  ['activite', 'Activité récente', 'history'],
];

const profiles = {
  enrollment_agent: ['Agent d’enrôlement', 'Enrôlement', 'Nouveau patient', [
    ['enrolement', 'Nouveau patient', 'user-plus'],
    ['patients', 'Patient existant', 'fingerprint', 'existing'],
  ]],
  emergency_agent: ['Agent des urgences', 'Urgences', 'Nouveau cas', [
    ['urgence', 'Nouveau cas', 'clipboard-plus'],
    ['cas', 'Rechercher un cas', 'scan-search', 'existing'],
  ]],
  doctor: ['Médecin', 'Suivi médical', 'Consulter un cas', [
    ['medecin', 'Décisions médicales', 'stethoscope'],
  ]],
  admin: ['Administrateur', 'Administration', 'Gérer les accès', [
    ['administration', 'Comptes', 'users'],
    ['references', 'Références', 'fingerprint', 'existing'],
  ]],
  auditor: ['Auditeur', 'Audit', 'Ouvrir le journal', [
    ['audit', 'Journal d’audit', 'logs'],
  ]],
};

export function profileFor(role) {
  const [label, group, primary, entries] = profiles[role];
  return { label, group, primary, entries, routes: [...common, ...entries] };
}

export function currentRoute(profile) {
  return profile.routes.find(([key]) => location.hash === '#' + key) || common[0];
}

export function pushRoute(name) {
  if (location.hash !== '#' + name) history.pushState(null, '', '#' + name);
}

export function navigate(name, selection = '') {
  pushRoute(name);
  window.dispatchEvent(new CustomEvent('biomed:navigate', { detail: selection }));
}
