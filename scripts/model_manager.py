"""Gestionnaire de modèles déclaratif du Local Audio MCP.

Commandes :
    python scripts/model_manager.py list
    python scripts/model_manager.py info <model_id>
    python scripts/model_manager.py status [--model <model_id>]
    python scripts/model_manager.py verify [--model <model_id>] [--sha]
    python scripts/model_manager.py deps   [--model <model_id>]
    python scripts/model_manager.py download --model <model_id> [--file <nom>] [--dry-run] [--yes]

Sécurité : téléchargement uniquement depuis les URL du registre, hôtes Hugging Face
autorisés, reprise par HTTP Range, vérification de taille (et SHA-256 si déclaré).
"""
import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audio_mcp.config import load  # noqa: E402
from audio_mcp.models import ModelRegistry  # noqa: E402

ALLOWED_HOSTS = ("huggingface.co", "cdn-lfs.huggingface.co", "cas-server.xethub.hf.co")


def _allowed(url: str) -> str:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host in ALLOWED_HOSTS or host.endswith(".huggingface.co"):
        return host
    raise SystemExit(f"REFUS: hôte non autorisé ({host}) - seules les sources HF déclarées sont permises")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def download_file(url: str, dest: Path, expected_size: int | None, source_page: str | None = None) -> int:
    _allowed(url)
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    existing = part.stat().st_size if part.exists() else 0
    headers = {"User-Agent": "local-audio-generator-mcp/0.2"}
    if existing:
        headers["Range"] = f"bytes={existing}-"
    token = os.environ.get("HF_TOKEN")  # jamais stocké dans un fichier du projet
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        response = urllib.request.urlopen(request, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            page = source_page or "la page officielle du modèle"
            raise SystemExit(
                f"ACCÈS REFUSÉ ({exc.code}) : le modèle est probablement soumis à autorisation.\n"
                f"  1. Consultez {page} et acceptez la licence / conditions d'utilisation.\n"
                f"  2. Authentifiez-vous dans l'environnement (HF_TOKEN) si la source le permet.\n"
                f"  3. Sinon, téléchargez les fichiers manuellement depuis la page officielle et "
                f"renseignez leur emplacement dans la configuration.\n"
                f"  Aucun token n'est jamais enregistré dans les fichiers du projet."
            ) from exc
        raise
    with response:
        mode = "ab" if existing and getattr(response, "status", 200) == 206 else "wb"
        if mode == "wb":
            existing = 0
        with open(part, mode) as out:
            while chunk := response.read(1024 * 1024):
                out.write(chunk)
    size = part.stat().st_size
    if expected_size is not None and size != expected_size:
        raise SystemExit(f"ÉCHEC: taille {size} != attendue {expected_size} (fichier partiel conservé)")
    part.replace(dest)
    return size


def model_entries(registry: ModelRegistry, model_id: str | None):
    return [registry.get(model_id)] if model_id else registry.entries


def cmd_list(registry, args):
    for entry in registry.list():
        size = entry["expected_size"] / 1024**3
        print(f"{entry['id']:<28} {entry['engine']:<14} {size:6.2f} Go  {entry['state']:<8} {entry['license']}")


def cmd_info(registry, args):
    print(json.dumps(registry.info(args.model_id), ensure_ascii=False, indent=2))


def cmd_status(registry, args):
    for entry in model_entries(registry, args.model):
        state = registry.check(entry["id"])
        print(f"{entry['id']:<28} {state['state']:<8} {state['files_ok']}/{state['files_total']} fichiers  "
              f"{state['actual_bytes'] / 1024**3:.2f}/{state['expected_bytes'] / 1024**3:.2f} Go")


def cmd_verify(registry, args):
    failed = 0
    for entry in model_entries(registry, args.model):
        state = registry.check(entry["id"])
        print(f"{entry['id']}: {state['state']} ({state['files_ok']}/{state['files_total']})")
        for item in state["files"]:
            if not item["ok"]:
                print(f"  MANQUANT/TAILLE: {item['name']} attendu={item['expected']} réel={item['actual']}")
        if args.sha:
            for declared in entry.get("files", []):
                if declared.get("sha256"):
                    path = registry.local_path(entry) / declared["name"]
                    if path.is_file():
                        actual = sha256_of(path)
                        ok = actual == declared["sha256"]
                        failed += 0 if ok else 1
                        print(f"  sha256 {declared['name']}: {'OK' if ok else 'ÉCHEC'}")
                else:
                    print(f"  sha256 {declared['name']}: non déclaré dans le registre")
    if failed:
        raise SystemExit(1)


def cmd_deps(registry, args):
    for entry in model_entries(registry, args.model):
        print(f"{entry['id']}:")
        for dep in entry.get("dependencies", []):
            if dep in registry.by_id:
                state = registry.check(dep)
                print(f"  modèle {dep}: {state['state']}")
            else:
                print(f"  environnement externe: {dep} (vérifier avec check_dependencies du serveur MCP)")


def cmd_download(registry, args):
    entry = registry.get(args.model)
    base = entry.get("download_url")
    if entry.get("gated"):
        print(f"ATTENTION: {args.model} est un modèle à accès restreint (gated).")
        print(f"  Licence / conditions : {entry.get('source')}")
        print("  Le téléchargement automatique peut échouer sans autorisation ni authentification.")
    if not base:
        raise SystemExit(f"{args.model} n'a pas de source de téléchargement déclarée")
    root = registry.local_path(entry)
    files = [f for f in entry.get("files", []) if not args.file or f["name"] == args.file]
    if not files:
        raise SystemExit(f"fichier inconnu : {args.file}")
    for item in files:
        url = base.rstrip("/") + "/" + item["name"]
        dest = root / item["name"]
        print(f"{item['name']} <- {url}")
        if args.dry_run:
            continue
        if not args.yes:
            raise SystemExit("REFUS: ajouter --yes pour télécharger réellement")
        size = download_file(url, dest, item.get("size"), source_page=entry.get("source"))
        print(f"  téléchargé: {size} octets -> {dest}")
    print("dry-run: aucun téléchargement effectué" if args.dry_run else "terminé")


def main():
    parser = argparse.ArgumentParser(description="gestionnaire de modèles Local Audio MCP")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("list", "info", "status", "verify", "deps", "download"):
        p = sub.add_parser(name)
        if name in ("status", "verify", "deps"):
            p.add_argument("--model")
        if name == "info":
            p.add_argument("model_id")
        if name == "verify":
            p.add_argument("--sha", action="store_true")
        if name == "download":
            p.add_argument("--model", required=True)
            p.add_argument("--file")
            p.add_argument("--dry-run", action="store_true")
            p.add_argument("--yes", action="store_true")
    args = parser.parse_args()
    registry = ModelRegistry(load())
    {"list": cmd_list, "info": cmd_info, "status": cmd_status, "verify": cmd_verify,
     "deps": cmd_deps, "download": cmd_download}[args.command](registry, args)


if __name__ == "__main__":
    main()
