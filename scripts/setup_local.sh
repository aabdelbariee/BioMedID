#!/usr/bin/env bash
set -Eeuo pipefail

# Installation locale reproductible de BioMed-ID.
# Le script ne télécharge pas les poids FaceNet par défaut. Pour les préparer,
# relancer avec PREPARE_FACENET=1 après avoir accepté les conditions du modèle.

ROOT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
PROFILE="${PROFILE:-combined}"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"
VENV_DIR="${VENV_DIR:-$ROOT_DIR/.venv/$PROFILE}"
SKIP_JAVA="${SKIP_JAVA:-0}"

case "$PROFILE" in
  e2) REQUIREMENTS="$ROOT_DIR/requirements-e2.txt" ;;
  e3) REQUIREMENTS="$ROOT_DIR/requirements-e3.txt" ;;
  combined) REQUIREMENTS="$ROOT_DIR/requirements.txt" ;;
  *) echo "PROFILE doit être e2, e3 ou combined" >&2; exit 2 ;;
esac

command -v "$PYTHON_BIN" >/dev/null || {
  echo "Python 3.12 est requis. Définir PYTHON_BIN si son chemin diffère." >&2
  exit 2
}

umask 077
mkdir -p "$(dirname "$VENV_DIR")"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/python" -m pip install --upgrade pip
"$VENV_DIR/bin/python" -m pip install -r "$REQUIREMENTS"
"$VENV_DIR/bin/python" -m pip check

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  ROOT_DIR="$ROOT_DIR" "$VENV_DIR/bin/python" - <<'PY'
import base64
import os
from pathlib import Path

root = Path(os.environ["ROOT_DIR"])

def secret() -> str:
    return base64.b64encode(os.urandom(32)).decode("ascii")

content = "\n".join(
    [
        "# Généré localement par scripts/setup_local.sh. Ne pas committer.",
        f"APP_MASTER_KEY={secret()}",
        f"AUDIT_HMAC_KEY={secret()}",
        f"SESSION_SECRET={secret()}",
        "SECURITY_DB_PATH=biomedid_security.db",
        "",
    ]
)
(root / ".env").write_text(content, encoding="utf-8")
PY
  chmod 600 "$ROOT_DIR/.env"
  echo "Secrets locaux générés dans .env (ignoré par Git)."
else
  echo ".env existe déjà ; aucune clé n'a été remplacée."
fi

if [[ "$SKIP_JAVA" != "1" && "$PROFILE" != "e2" ]]; then
  JAVA_BIN="${JAVA_BIN:-${JAVA_HOME:+$JAVA_HOME/bin/java}}"
  JAVA_BIN="${JAVA_BIN:-java}"
  MAVEN_BIN="${MAVEN_BIN:-mvn}"
  command -v "$JAVA_BIN" >/dev/null || {
    echo "Java 17 est requis pour fingerprint-engine." >&2
    exit 2
  }
  command -v "$MAVEN_BIN" >/dev/null || {
    echo "Maven 3.9+ est requis. Définir MAVEN_BIN vers mvn/mvn.cmd." >&2
    exit 2
  }
  java_version="$($JAVA_BIN -version 2>&1 | sed -n 's/.*version "\([0-9][0-9]*\).*/\1/p' | head -n 1)"
  [[ "$java_version" == "17" ]] || {
    echo "Java 17 requis, version détectée : ${java_version:-inconnue}." >&2
    exit 2
  }
  (cd "$ROOT_DIR" && "$MAVEN_BIN" -B -ntp -f fingerprint-engine/pom.xml clean package)
  echo "JAR compilé : $ROOT_DIR/fingerprint-engine/target/fingerprint-engine-0.1.0.jar"
fi

mkdir -p "$ROOT_DIR/.venv/torch"
echo "Pour le modèle FaceNet : TORCH_HOME=$ROOT_DIR/.venv/torch"
if [[ "${PREPARE_FACENET:-0}" == "1" ]]; then
  TORCH_HOME="$ROOT_DIR/.venv/torch" "$VENV_DIR/bin/python" -c \
    'from backend.app.biometrics.face import FaceEngine; FaceEngine()'
  echo "Poids FaceNet préparés dans $ROOT_DIR/.venv/torch."
else
  echo "Poids FaceNet non téléchargés. PREPARE_FACENET=1 les prépare explicitement."
fi

echo
echo "Installation terminée pour le profil $PROFILE."
echo "Avant uvicorn : set -a; . ./.env; set +a"
echo "Puis : $VENV_DIR/bin/python -m uvicorn backend.app.main:app --reload"
