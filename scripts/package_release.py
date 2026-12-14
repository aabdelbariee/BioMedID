"""Construit l'archive académique BioMed-ID sans secrets ni données privées."""
from __future__ import annotations

import argparse
import hashlib
import shutil
import stat
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

DEFAULT_NAME = "projet_final_GroupeNUM_v1.0.0.zip"
FORBIDDEN_SUFFIXES = {
    ".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".npz", ".npy",
    ".pkl", ".pickle", ".cbor", ".pt", ".key", ".pem",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def forbidden(relative: Path) -> bool:
    text = relative.as_posix()
    if relative.name in {".env", ".coverage", ".DS_Store"}:
        return True
    if any(
        part in {".git", ".venv", ".pytest_cache", ".ruff_cache", "__pycache__", "secrets"}
        for part in relative.parts
    ):
        return True
    if text.startswith(("evaluation/results/", "fingerprint-engine/target/")):
        return True
    return relative.suffix.lower() in FORBIDDEN_SUFFIXES


def collect(root: Path) -> list[Path]:
    return sorted(
        path.relative_to(root)
        for path in root.rglob("*")
        if path.is_file() and not forbidden(path.relative_to(root))
    )


def manifest(root: Path, files: list[Path]) -> str:
    lines = [
        "BioMed-ID — manifeste de l'archive académique",
        "Les chemins sont relatifs au répertoire BioMedID de l'archive.",
        "Les secrets, bases locales, caches, binaires de build et datasets privés sont exclus.",
        "",
    ]
    lines.extend(f"{sha256(root / relative)}  {relative.as_posix()}" for relative in files)
    return "\n".join(lines) + "\n"


def write_zip(root: Path, archive: Path, files: list[Path]) -> None:
    archive.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive, "w", compression=ZIP_DEFLATED, compresslevel=9) as output:
        for relative in files:
            info = ZipInfo(f"BioMedID/{relative.as_posix()}")
            info.date_time = (2026, 12, 14, 0, 0, 0)
            info.compress_type = ZIP_DEFLATED
            mode = 0o100755 if (root / relative).stat().st_mode & stat.S_IXUSR else 0o100644
            info.external_attr = mode << 16
            output.writestr(info, (root / relative).read_bytes())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default=DEFAULT_NAME)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    output_dir = (args.output_dir or root.parent / "BioMedID-release").resolve()
    archive = output_dir / args.name
    if archive.suffix.lower() != ".zip":
        raise SystemExit("Le nom de l'archive doit se terminer par .zip")

    with tempfile.TemporaryDirectory(prefix="biomedid-package-") as temporary:
        stage = Path(temporary) / "BioMedID"
        shutil.copytree(root, stage, ignore=shutil.ignore_patterns(".git", ".venv", "secrets"))
        files = collect(stage)
        (stage / "ARTIFACT_MANIFEST.txt").write_text(manifest(stage, files), encoding="utf-8")
        files.append(Path("ARTIFACT_MANIFEST.txt"))
        write_zip(stage, archive, sorted(files))

    manifest_path = output_dir / "ARTIFACT_MANIFEST.txt"
    manifest_path.write_text(manifest(root, collect(root)), encoding="utf-8")
    checksums = output_dir / "SHA256SUMS"
    checksums.write_text(
        f"{sha256(archive)}  {archive.name}\n"
        f"{sha256(manifest_path)}  {manifest_path.name}\n",
        encoding="utf-8",
    )
    print(f"Archive : {archive}")
    print(f"Manifest : {manifest_path}")
    print(f"SHA-256 : {checksums}")
    print(f"Archive SHA-256 : {sha256(archive)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
