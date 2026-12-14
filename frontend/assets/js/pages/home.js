import { api } from '../api.js';
import { academicBanner, card, el, loading, notice, pageHeading, statusPill } from '../components.js';

const roleLabels = {
  enrollment_agent: 'Agent d’enrôlement',
  emergency_agent: 'Agent des urgences',
  doctor: 'Médecin',
  admin: 'Administrateur',
  auditor: 'Auditeur',
};

const roleGuidance = {
  enrollment_agent: 'Créez un patient fictif puis transmettez une ou deux captures aux moteurs d’enrôlement autorisés.',
  emergency_agent: 'Ouvrez un cas, utilisez une autorisation médicale et lancez une identification contrôlée.',
  doctor: 'Consultez un cas, motivez la première décision puis demandez séparément l’accès au résumé fictif.',
  admin: 'Gérez les états de comptes et le cycle de vie des références sans accéder aux données médicales.',
  auditor: 'Consultez les événements expurgés et filtrez la traçabilité par action, résultat ou cas.',
};

export function renderHome({ actor, navigate }) {
  const root = el('div', { className: 'content-inner', id: 'main-content' });
  const role = actor.role;
  const actionRoute = role === 'enrollment_agent' ? 'enrolement' : role === 'emergency_agent' ? 'urgence' : role === 'doctor' ? 'medecin' : role === 'admin' ? 'administration' : 'audit';
  const actionLabel = role === 'enrollment_agent' ? 'Ouvrir l’enrôlement' : role === 'emergency_agent' ? 'Ouvrir le poste urgence' : role === 'doctor' ? 'Ouvrir l’espace médecin' : role === 'admin' ? 'Gérer les accès' : 'Consulter l’audit';
  root.append(
    academicBanner(),
    pageHeading('Poste de confiance', `Bonjour, ${actor.staff_id}`, 'Bienvenue dans l’espace de démonstration BioMed-ID. Les autorisations serveur restent la source de vérité.', [
      el('button', { className: 'button button-primary', text: actionLabel, on: { click: () => navigate(actionRoute) }, attrs: { type: 'button' } }),
    ]),
  );
  const healthCard = card('État de la plateforme', 'Contrôle public du service FastAPI', el('div', { className: 'stack-sm' }, [loading('Vérification du service…')]), { icon: '◉' });
  const body = healthCard.querySelector('.card-body');
  api.health().then((health) => {
    body.replaceChildren(notice(`API ${health.service} · base ${health.database} · moteurs ${health.biometrics}`, 'success', 'Service disponible'));
  }).catch((error) => {
    body.replaceChildren(notice(error.message, 'error', 'Service indisponible'));
  });

  const cards = [
    card('Votre périmètre', roleLabels[role] || role, el('div', { className: 'metric' }, [
      el('span', { className: 'metric-label', text: 'Hôpital simulé' }),
      el('strong', { className: 'metric-value', text: actor.hospital_id }),
      statusPill('MFA validée', 'success'),
    ]), { icon: '◎' }),
    card('Mission du rôle', '', el('p', { className: 'lead', text: roleGuidance[role] || 'Périmètre non documenté.' }), { icon: '✦' }),
    healthCard,
  ];
  root.append(el('div', { className: 'grid grid-3' }, cards));
  root.append(el('div', { className: 'grid grid-2 section-gap' }, [
    card('Règle de confiance', 'Toujours visible dans les résultats biométriques', notice('Une identité proposée par la biométrie est toujours affichée comme « Identité candidate non confirmée ». Aucun score n’est converti en probabilité.', 'warning', 'Décision humaine obligatoire'), { className: 'border-accent', icon: '!' }),
    card('Protection des données', 'Ce que le navigateur ne conserve pas', notice('Les jetons et les fichiers biométriques restent en mémoire pendant la requête. Aucun gabarit, secret ou fichier original n’est placé dans le stockage local ou dans les URL.', 'info', 'Navigation minimisée'), { icon: '◇' }),
  ]));
  return root;
}
