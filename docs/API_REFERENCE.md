# API FastAPI BioMed-ID

## Démarrage local

La configuration de production refuse de démarrer si les trois secrets
obligatoires sont absents. Copier `.env.example`, générer trois valeurs base64
d'au moins 32 octets, puis les exporter dans l'environnement du processus :

```bash
python -m pip install -r requirements.txt
python -m uvicorn backend.app.main:app --reload
```

La documentation interactive est disponible sur `/docs` et le contrat OpenAPI
sur `/openapi.json`. Les tests utilisent `create_app(SecuritySettings.for_testing())`
et des moteurs biométriques injectés ; ils ne chargent donc ni modèle réel ni
jeu de données personnel.

## Parcours public

1. `POST /auth/login`, puis `POST /auth/mfa/verify` avec le jeton partiel et le
   code TOTP. Envoyer ensuite `Authorization: Bearer <token>`.
2. `POST /patients` et `POST /patients/{patient_id}/enroll` (multipart avec
   `gallery_id`, `face` et/ou `fingerprint`). Les réponses ne contiennent que
   les métadonnées de référence.
3. `POST /emergencies`, `POST /emergencies/authorizations`, puis
   `POST /emergencies/search` (multipart et en-têtes uniques
   `X-Request-Id`/`X-Timestamp`).
4. Pour un résultat candidat, `POST /emergencies/{case_id}/summary-access`
   puis `GET /emergencies/{case_id}/summary?result_id=...&grant_id=...`.

Les transitions de référence sont exposées par
`PATCH /references/{reference_id}/status` et `DELETE /references/{reference_id}`.
Les opérations sensibles exigent MFA, RBAC, périmètre hospitalier et, lorsque
nécessaire, anti-rejeu. Une identité reste toujours `unconfirmed`.
