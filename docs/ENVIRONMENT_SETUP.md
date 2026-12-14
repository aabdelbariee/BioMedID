# Reproduire la baseline BioMed-ID

Les commandes ci-dessous s’exécutent sous zsh ou bash depuis la racine du clone. La référence Git est `4290fbcbfd43dacad4645d70569a62d737894415`. Sur ce poste, la branche `feat/final-integration` existe déjà.

| Élément | Version vérifiée |
| --- | --- |
| Poste de test | macOS 26.6.2 (25G83), Intel x86_64, calcul CPU |
| Python / pip / Pytest | 3.12.14 / 26.2.1 / 9.2.0 |
| SQLite | 3.54.0 via Python, 3.51.0 pour le client système |
| E2 | FastAPI 0.162.2, Pydantic 2.13.4, cryptography 50.0.2, argon2-cffi 25.1.0, PyOTP 2.12.5 |
| E3 | torch 2.2.2, torchvision 0.17.2, facenet-pytorch 2.6.0, NumPy 1.26.4, Pillow 10.2.0 |
| Java / Maven | OpenJDK 17.0.16 Homebrew, Apache Maven 3.9.9, SourceAFIS 3.18.1 via le POM |
| Git | 2.51.2 |

## Préparer Python

Trois environnements permettent de tester E2 seul, la livraison E3 seule et la coexistence de leurs dépendances. La résolution commune et les imports natifs réussissent sur ce poste. Exécuter ce bloc dans un clone neuf avec accès à l’index de paquets.

```sh
umask 077
repo_root="$(pwd -P)"
python3.12 -m venv .venv/e2
python3.12 -m venv .venv/e3
python3.12 -m venv .venv/combined
.venv/e2/bin/python -m pip install --dry-run -r requirements-e2.txt
.venv/e2/bin/python -m pip install -r requirements-e2.txt
.venv/e3/bin/python -m pip install --dry-run --only-binary=:all: -r requirements-e3.txt
.venv/e3/bin/python -m pip install --only-binary=:all: -r requirements-e3.txt
.venv/combined/bin/python -m pip install --dry-run -r requirements-e2.txt -r requirements-e3.txt
.venv/combined/bin/python -m pip install -r requirements-e2.txt -r requirements-e3.txt
for profile in e2 e3 combined; do
  ".venv/$profile/bin/python" -m pip check
done
export TORCH_HOME="$repo_root/.venv/torch"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
```

Pip lit directement le fichier E3 en UTF-16. Les bornes déclarées par facenet-pytorch 2.6.0 sont compatibles avec les quatre versions installées de torch, torchvision, NumPy et Pillow. Le premier chargement de `FaceEngine` télécharge les poids VGGFace2 depuis la release amont. Sur cette machine, `$TORCH_HOME/checkpoints/20180402-114759-vggface2.pt` mesure 111 898 327 octets et son SHA-256 local est `281cebca8662831adb987a874bdcb36e73f5b1c6dc5ee5878f305e985625d99b`. Le test d’image synthétique sans visage en a également besoin.

**Particularité Intel.** La résolution E2 avec un index limité aux wheels publiés échoue sur `cryptography==50.0.2`. Pip en mode normal a trouvé dans son cache une wheel compatible `cp312-abi3-macosx_10_12_x86_64`. Sur la même plateforme, la réserve locale ci-dessous permet une installation exacte sans compilation. Une machine dépourvue de cette wheel doit résoudre les prérequis de construction de cette version ou disposer d’une wheel compatible vérifiée. Les autres architectures n’ont pas été testées.

### Réinstallation exacte sur ce poste

La mission a conservé sous `.venv/` les listes figées `locks/e2.txt` (35 distributions) et `locks/combined.txt` (52), ainsi que les 53 wheels nécessaires aux deux profils, avec leur manifeste SHA-256. E3 dispose déjà de ses 25 pins. La différence de version d’`idna` entre E2 seul (3.22) et l’environnement combiné (3.21, fixé par E3) est attendue. Ces artefacts locaux sont ignorés par Git.

```sh
(cd .venv/wheelhouse && shasum -c SHA256SUMS)
python3.12 -m venv .venv/repro
.venv/repro/bin/python -m pip install --no-index --only-binary=:all: \
  --find-links .venv/wheelhouse -r .venv/locks/combined.txt
.venv/repro/bin/python -m pip check
.venv/repro/bin/python -m pytest backend/tests/ -q --ignore=backend/tests/test_real_face_integration.py
```

Pour reconstituer le verrou combiné sur une autre installation Intel, fournir les deux fichiers de dépendances du dépôt à pip et fixer les dépendances transitives supplémentaires suivantes dans un fichier de contraintes pip (une entrée par ligne, option `-c`).

```text
annotated-doc==0.0.7
annotated-types==0.8.0
anyio==4.16.0
argon2-cffi-bindings==26.2.0
cffi==2.1.1
coverage==7.18.0
h11==0.16.0
httpcore==1.0.9
markdown-it-py==4.3.0
mdurl==0.1.2
opentelemetry-api==1.46.1
pycparser==3.12
pydantic-core==2.46.4
pyyaml==6.0.4
rich==15.0.0
starlette==1.10.0
stevedore==5.10.0
typing-inspection==0.4.5
```

## Préparer Java et la copie d’exécution

Le JDK sélectionné par défaut sur le poste était en version 24. Le bloc suivant sélectionne le JDK 17 et installe Maven depuis Maven Central dans le clone.

```sh
export JAVA_HOME=/usr/local/opt/openjdk@17/libexec/openjdk.jdk/Contents/Home
export PATH="$JAVA_HOME/bin:$repo_root/.venv/tools/apache-maven-3.9.9/bin:$PATH"
mkdir -p .venv/tools
(
  set -e
  cd .venv/tools
  archive=apache-maven-3.9.9-bin.tar.gz
  curl --fail --location --output "$archive" "https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.9/$archive"
  printf '%s  %s\n' a555254d6b53d267965a3404ecb14e53c3827c09c3b94b5678835887ab404556bfaf78dcfe03ba76fa2508649dca8531c74bca4d5846513522404d48e8c4ac8b "$archive" | shasum -a 512 -c -
  tar -xzf "$archive"
)
java -version
mvn -version
```

Les deux ZIP privés et leurs emplacements d’extraction figurent dans l’[inventaire](BASELINE_AUDIT.md). Pour repartir des ZIP internes, vérifier les SHA-256 indiqués dans l’inventaire puis extraire chacun dans son propre répertoire `source/` vide. Sur le poste préparé, ces répertoires existent. La commande suivante constitue la copie de test à partir de décembre et écarte les captures, les archives et le JAR précompilé.

```sh
ref_dec="$repo_root/../BioMedID-references/decembre/source/BioMedID_E3_Livraison"
run_dec="$repo_root/.venv/runs/decembre"
mkdir -p "$run_dec"
rsync -r --prune-empty-dirs --include='*/' --include='*.py' --include='*.java' \
  --include='pom.xml' --include='chimeric_mapping.json' --include='requirements-e3.txt' \
  --exclude='*' "$ref_dec/" "$run_dec/"
mvn -B -ntp -f "$run_dec/fingerprint-engine/pom.xml" clean package
```

Le JAR utilisé pour les essais est `$run_dec/fingerprint-engine/target/fingerprint-engine-0.1.0.jar`. Le premier build télécharge les dépendances Maven. `clean` vise exclusivement la copie de test. Les avertissements de Shade et l’absence de tests Java sont consignés dans l’audit.

## Rejouer les contrôles

Les essais E2 utilisent des configurations éphémères dans leurs fixtures. Aucune initialisation d’un compte de démonstration ni création d’un fichier `.env` ne sont nécessaires.

```sh
.venv/e2/bin/python -m pytest backend/tests/security/ -q
.venv/e2/bin/python -m pytest backend/tests/security/ -q --cov=backend/app/security --cov-report=term-missing
.venv/e2/bin/python -m ruff check backend/app/security backend/tests/security
.venv/e2/bin/python -m bandit -r backend/app/security scripts/seed_demo_staff.py
.venv/e3/bin/python -m pytest backend/tests/ -q --ignore=backend/tests/security --ignore=backend/tests/test_real_face_integration.py
.venv/combined/bin/python -m pytest backend/tests/ -q --tb=line
(cd "$ref_dec" && PYTHONDONTWRITEBYTECODE=1 python3.12 -m evaluation.verify_chimeric_dataset)
(cd "$run_dec" && "$repo_root/.venv/e3/bin/python" -m pytest backend/tests/ -q --tb=line)
(cd "$run_dec" && "$repo_root/.venv/e3/bin/python" -m pytest backend/tests/ -q \
  --ignore=backend/tests/test_real_face_integration.py \
  -k 'not (test_real_report_consistency or test_real_report_counts or test_report_distinguishes_metrics or test_report_markdown_has_clear_warning)')
```

La configuration `pytest.ini` limite la collecte aux suites `backend/tests` et
`tests` ; les tests faciaux réels sont automatiquement marqués *skipped* si le
jeu de données local n'est pas présent. La dernière commande sélectionne le
sous-ensemble reproductible de décembre. Les commandes suivantes reproduisent
l'essai du script d'évaluation sur des images générées. Le dossier temporaire
contient les entrées et les exports pendant l'essai.

```sh
(
  set -e
  cd "$run_dec"
  "$repo_root/.venv/e3/bin/python" - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import numpy as np
from PIL import Image

with TemporaryDirectory() as work:
    root = Path(work)
    for identity in range(101, 111):
        folder = root / "input" / str(identity)
        folder.mkdir(parents=True)
        for capture in range(1, 9):
            rng = np.random.default_rng(identity * 10 + capture)
            pixels = rng.integers(0, 256, (256, 256), dtype=np.uint8)
            Image.fromarray(pixels).save(folder / f"{identity}_{capture}.tif")
    subprocess.run([sys.executable, "-m", "evaluation.evaluate_fingerprint",
                    "--dataset", str(root / "input"), "--output", str(root / "results")],
                   check=True, stdout=subprocess.DEVNULL)
    print(sorted(file.name for file in (root / "results").iterdir()))
PY
)
```

Pour le protocole d’origine, `evaluation.evaluate_fingerprint` utilise 80 captures et écrit des CSV/JSON. `evaluation.demo_chimeric_multimodal` charge FaceNet et crée une galerie CBOR en clair dans son répertoire de travail. Réserver ces deux parcours sur captures à une copie privée dédiée, une fois les droits d’usage établis. Conserver le JAR reconstruit pour tester les mêmes sources.
