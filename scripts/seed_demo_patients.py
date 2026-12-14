"""Initialise les patients et résumés fictifs sans enrôler de biométrie.

Le script réutilise le générateur de comptes E2. Les secrets sont uniquement
écrits dans ``secrets/`` (ignoré par Git) et les cinq profils patients sont
fictifs. Aucun dataset visage ou empreinte n'est ouvert par ce parcours.

Usage : définir les secrets documentés dans ``.env.example``, puis exécuter :
``python scripts/seed_demo_patients.py``.
"""
from __future__ import annotations

import os
import pathlib
import sqlite3
import sys
from typing import Any

_ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

HOSPITAL_ID = "HOP_DEMO"
GALLERY_ID = "GAL_DEMO"

DEMO_PATIENTS = (
    {
        "patient_id": "PAT_DEMO_001",
        "notes": "Traumatisme fictif du membre supérieur, surveillance standard.",
        "allergies": "Aucune allergie déclarée",
        "medications": "Aucun traitement déclaré",
        "conditions": "Aucun antécédent déclaré",
    },
    {
        "patient_id": "PAT_DEMO_002",
        "notes": "Malaise fictif, constantes à contrôler selon le protocole simulé.",
        "allergies": "Pénicilline (donnée fictive)",
        "medications": "Aucun traitement déclaré",
        "conditions": "Asthme fictif stabilisé",
    },
    {
        "patient_id": "PAT_DEMO_003",
        "notes": "Chute fictive sans perte de connaissance signalée.",
        "allergies": "Aucune allergie déclarée",
        "medications": "Traitement fictif non renseigné",
        "conditions": "Aucun antécédent déclaré",
    },
    {
        "patient_id": "PAT_DEMO_004",
        "notes": "Douleur thoracique fictive, évaluation médicale requise.",
        "allergies": "Latex (donnée fictive)",
        "medications": "Aucun traitement déclaré",
        "conditions": "Hypertension fictive connue",
    },
    {
        "patient_id": "PAT_DEMO_005",
        "notes": "Patient fictif non communicant, identité à proposer uniquement.",
        "allergies": "Information non disponible dans la simulation",
        "medications": "Information non disponible dans la simulation",
        "conditions": "Information non disponible dans la simulation",
    },
)


def seed_demo_patients(repository: Any) -> list[str]:
    """Crée le périmètre, les patients et les résumés sans référence biométrique."""
    repository.ensure_hospital(HOSPITAL_ID, "Hôpital fictif BioMed-ID")
    try:
        repository.get_gallery(GALLERY_ID, hospital_id=HOSPITAL_ID)
    except LookupError:
        repository.create_gallery(GALLERY_ID, HOSPITAL_ID, "Galerie fictive de démonstration")

    created: list[str] = []
    for patient in DEMO_PATIENTS:
        try:
            repository.get_patient(patient["patient_id"], hospital_id=HOSPITAL_ID)
        except LookupError:
            repository.create_patient(patient["patient_id"], HOSPITAL_ID)
        try:
            repository.get_medical_summary(
                patient_id=patient["patient_id"], hospital_id=HOSPITAL_ID
            )
        except LookupError:
            repository.create_medical_summary(
                patient_id=patient["patient_id"],
                hospital_id=HOSPITAL_ID,
                emergency_notes=patient["notes"],
                allergies=patient["allergies"],
                medications=patient["medications"],
                conditions=patient["conditions"],
            )
        created.append(patient["patient_id"])
    return created


def main() -> int:
    from backend.app.security.config import SecuritySettings
    from backend.app.security.crypto import TemplateCrypto
    from backend.app.storage.database_api import open_database
    from backend.app.storage.repositories import StorageRepository
    from scripts.seed_demo_staff import _format_credentials, seed_demo_staff

    env = {**os.environ}
    try:
        settings = SecuritySettings.from_env(env)
    except Exception as exc:  # noqa: BLE001
        print(f"Configuration manquante : {exc}", file=sys.stderr)
        print("Définir APP_MASTER_KEY, AUDIT_HMAC_KEY, SESSION_SECRET.", file=sys.stderr)
        return 2

    conn = open_database(settings.db_path)
    repository = StorageRepository(conn, TemplateCrypto(settings))
    try:
        try:
            credentials = seed_demo_staff(conn, settings)
        except sqlite3.IntegrityError:
            credentials = []
            print("Les comptes de démo existent déjà ; ils sont conservés.")
        patient_ids = seed_demo_patients(repository)
    except Exception as exc:  # noqa: BLE001
        conn.close()
        print(f"Initialisation impossible : {exc}", file=sys.stderr)
        return 1

    if credentials:
        secret_dir = _ROOT / "secrets"
        secret_dir.mkdir(exist_ok=True)
        (secret_dir / "demo_staff_credentials.txt").write_text(
            _format_credentials(credentials), encoding="utf-8"
        )
        print(f"Identifiants E2 écrits dans {secret_dir / 'demo_staff_credentials.txt'} (ignoré par Git).")
    print(f"Patients fictifs prêts : {', '.join(patient_ids)}")
    print("Aucun gabarit biométrique n'a été enrôlé.")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
