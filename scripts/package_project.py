#!/usr/bin/env python3
"""Package PharmaIntel project into a .zip archive with manifest log and SHA-256 hash."""

import hashlib
import zipfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_DIR_NAMES = {
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "ENV",
    "cache",
    "output",
    "data",
    "dist",
    "build",
    ".trae",
    ".git",
    "test_output_quick",
    "htmlcov",
    ".pytest_cache",
    ".idea",
    ".vscode",
}

EXCLUDED_DIR_PREFIXES = {
    "sources/05_EMA",
    "sources/metadata",
    "sources/reports",
    "sources/pmda_drugfuture",
}

EXCLUDED_FILE_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".log",
    ".db",
    ".sqlite",
    ".pem",
    ".key",
    ".secret",
}

EXCLUDED_FILE_NAMES = {
    ".env",
    ".coverage",
    "bandit-report.json",
    "safety-report.json",
    "pip-audit-report.json",
}

EXCLUDED_SUFFIX_IN_SOURCES_DATA = {
    ".json",
    ".html",
    ".pdf",
}

EXCLUDED_DIR_SUFFIX_PAIRS = {
    ("pharmaintel-ui", "dist"),
    ("pharmaintel-ui", "dist_backup"),
}

BACKEND_SOURCE_DIRS = {
    "sources",
    "parser",
    "quality_pipeline",
    "reports",
    "routes",
    "models",
    "utils",
    "sources_data",
}

ROOT_DOC_FILES = {
    "README.md",
    "DEPLOY.md",
    "CHANGELOG_v0.2.md",
    "CONTRIBUTING.md",
    "LOCAL_DEPLOY.md",
    "LOCAL_DEPLOY_DETAILED.md",
    "DRUG_SEARCH_ENHANCEMENT.md",
}

FRONTEND_CONFIG_FILES = {
    "pharmaintel-ui/package.json",
    "pharmaintel-ui/tsconfig.json",
    "pharmaintel-ui/tsconfig.app.json",
    "pharmaintel-ui/tsconfig.node.json",
    "pharmaintel-ui/vite.config.ts",
    "pharmaintel-ui/tailwind.config.js",
    "pharmaintel-ui/postcss.config.js",
    "pharmaintel-ui/eslint.config.js",
    "pharmaintel-ui/vitest.config.ts",
    "pharmaintel-ui/index.html",
    "pharmaintel-ui/components.json",
    "pharmaintel-ui/.npmrc",
    "pharmaintel-ui/.gitignore",
}

FRONTEND_LOCK_FILES = {
    "pharmaintel-ui/pnpm-lock.yaml",
    "pharmaintel-ui/package-lock.json",
}

DOCKER_INFRA_FILES = {
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.prod.yml",
    "nginx.conf",
    "nginx/nginx.prod.conf",
    "pharmaintel-ui/nginx.conf",
    "pharmaintel-ui/Dockerfile",
}


def read_version():
    version_file = PROJECT_ROOT / "VERSION"
    if version_file.exists():
        return version_file.read_text(encoding="utf-8").strip()
    return "unknown"


def _is_excluded_dir_name(dir_name: str) -> bool:
    return dir_name in EXCLUDED_DIR_NAMES


def _is_excluded_dir_path(rel_path_str: str) -> bool:
    parts = Path(rel_path_str).parts
    for prefix in EXCLUDED_DIR_PREFIXES:
        prefix_parts = tuple(prefix.split("/"))
        if parts[: len(prefix_parts)] == prefix_parts:
            return True
    return False


def _is_excluded_file(rel_path: Path) -> bool:
    name = rel_path.name
    if name in EXCLUDED_FILE_NAMES:
        return True
    if rel_path.suffix in EXCLUDED_FILE_SUFFIXES:
        return True
    parts = rel_path.parts
    if parts[0] == "sources_data" and len(parts) > 1:
        if rel_path.suffix in EXCLUDED_SUFFIX_IN_SOURCES_DATA:
            return True
    for dir_name, subdir in EXCLUDED_DIR_SUFFIX_PAIRS:
        if dir_name in parts and subdir in parts:
            return True
    return False


def _should_include_path(rel_path: Path) -> bool:
    rel_str = rel_path.as_posix()
    for part in rel_path.parts:
        if _is_excluded_dir_name(part):
            return False
    if _is_excluded_dir_path(rel_str):
        return False
    if _is_excluded_file(rel_path):
        return False
    return True


def collect_files():
    included = []
    warnings = []

    specific_files = set()
    specific_files.update(FRONTEND_CONFIG_FILES)
    specific_files.update(FRONTEND_LOCK_FILES)
    specific_files.update(DOCKER_INFRA_FILES)
    specific_files.update(ROOT_DOC_FILES)
    specific_files.add("requirements.txt")
    specific_files.add(".env.example")
    specific_files.add("VERSION")
    specific_files.add(".gitignore")
    specific_files.add(".security.yml")
    specific_files.add("logging.ini")
    specific_files.add("pytest.ini")
    specific_files.add("playwright.config.py")

    for sf in specific_files:
        full = PROJECT_ROOT / sf
        if full.exists():
            rel = Path(sf)
            if _should_include_path(rel):
                included.append(full)
            else:
                warnings.append(f"Specific file excluded by rules: {sf}")
        else:
            warnings.append(f"Specific file not found: {sf}")

    specific_dirs = [
        "pharmaintel-ui/src",
        "pharmaintel-ui/public",
        ".github",
        "monitoring/prometheus",
        "docs",
        "tests",
        "scripts",
        "parser",
        "quality_pipeline",
        "reports",
        "routes",
        "models",
        "utils",
        "sources_data",
    ]

    for sd in specific_dirs:
        full_dir = PROJECT_ROOT / sd
        if not full_dir.exists():
            warnings.append(f"Specific directory not found: {sd}")
            continue
        for f in full_dir.rglob("*"):
            if not f.is_file():
                continue
            try:
                rel = f.relative_to(PROJECT_ROOT)
            except ValueError:
                continue
            if _should_include_path(rel):
                included.append(f)

    for f in PROJECT_ROOT.glob("*.py"):
        rel = f.relative_to(PROJECT_ROOT)
        if _should_include_path(rel):
            included.append(f)

    for f in (PROJECT_ROOT / "sources").glob("*.py"):
        rel = f.relative_to(PROJECT_ROOT)
        if _should_include_path(rel):
            included.append(f)

    for f in (PROJECT_ROOT / "sources" / "llm_pipeline").glob("*.py"):
        rel = f.relative_to(PROJECT_ROOT)
        if _should_include_path(rel):
            included.append(f)

    seen = set()
    unique = []
    for f in included:
        try:
            rel = f.relative_to(PROJECT_ROOT)
        except ValueError:
            continue
        key = rel.as_posix()
        if key not in seen:
            seen.add(key)
            unique.append(f)

    unique.sort(key=lambda f: f.relative_to(PROJECT_ROOT).as_posix())
    return unique, warnings


def categorize_file(rel_path: Path):
    parts = rel_path.parts
    name = rel_path.name
    suffix = rel_path.suffix
    rel_str = rel_path.as_posix()

    if parts[0] == "pharmaintel-ui" and "src" in parts:
        return "Frontend Source Code"

    if parts[0] == "tests":
        return "Tests"

    if parts[0] == "scripts":
        return "Scripts"

    if parts[0] == "docs":
        return "Documentation"

    if parts[0] == ".github":
        return "CI/CD"

    if parts[0] == "monitoring":
        return "Monitoring"

    if rel_str in DOCKER_INFRA_FILES or name == "Dockerfile" or name.startswith("docker-compose") or name.startswith("nginx"):
        return "Docker & Infrastructure"

    if parts[0] in BACKEND_SOURCE_DIRS and suffix == ".py":
        return "Backend Source Code"

    if len(parts) == 1 and suffix == ".py":
        return "Backend Source Code"

    if suffix in (".yml", ".yaml", ".json", ".ini", ".toml", ".cfg", ".conf"):
        return "Configuration Files"

    if name == ".env.example" or name == ".gitignore" or name == ".npmrc" or name == ".security.yml":
        return "Configuration Files"

    if rel_str in FRONTEND_CONFIG_FILES or rel_str in FRONTEND_LOCK_FILES:
        return "Configuration Files"

    if name == "VERSION" or name == "requirements.txt":
        return "Configuration Files"

    if suffix == ".md" and len(parts) == 1:
        return "Documentation"

    if parts[0] == "pharmaintel-ui" and name in (
        "package.json",
        "pnpm-lock.yaml",
        "package-lock.json",
    ):
        return "Configuration Files"

    return "Configuration Files"


def human_size(size_bytes):
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f} MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"


def sha256_file(filepath: Path):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    print("=" * 60)
    print("  PharmaIntel Project Packaging Tool")
    print("=" * 60)

    version = read_version()
    timestamp = datetime.now()
    ts_str = timestamp.strftime("%Y%m%d_%H%M%S")
    base_name = f"PharmaIntel_v{version}_{ts_str}"

    zip_path = PROJECT_ROOT / f"{base_name}.zip"
    manifest_path = PROJECT_ROOT / f"{base_name}_MANIFEST.log"
    hash_path = PROJECT_ROOT / f"{base_name}.sha256"

    print(f"\nProject version : {version}")
    print(f"Timestamp       : {timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Archive name    : {zip_path.name}")

    print("\n[1/4] Collecting files...")
    files, warnings = collect_files()
    print(f"      Found {len(files)} files to include")
    if warnings:
        print(f"      {len(warnings)} warning(s)")

    print("[2/4] Creating zip archive...")
    total_uncompressed = 0
    categorized = {}

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for i, f in enumerate(files, 1):
            try:
                rel = f.relative_to(PROJECT_ROOT)
                arc_name = rel.as_posix()
                file_size = f.stat().st_size
                total_uncompressed += file_size
                zf.write(f, arc_name)
                cat = categorize_file(rel)
                categorized.setdefault(cat, []).append((arc_name, file_size))
                if i % 50 == 0 or i == len(files):
                    print(f"      Progress: {i}/{len(files)} files")
            except Exception as e:
                warnings.append(f"Failed to add {f}: {e}")

    zip_size = zip_path.stat().st_size
    print(f"      Archive size: {human_size(zip_size)}")

    print("[3/4] Calculating SHA-256 hash...")
    sha256_hash = sha256_file(zip_path)
    print(f"      {sha256_hash}")

    print("[4/4] Writing manifest and hash files...")

    excluded_patterns = sorted(
        list(EXCLUDED_DIR_NAMES)
        + [f"{p}/*" for p in EXCLUDED_DIR_PREFIXES]
        + list(EXCLUDED_FILE_SUFFIXES)
        + list(EXCLUDED_FILE_NAMES)
        + ["sources_data/**/*.json", "sources_data/**/*.html", "sources_data/**/*.pdf"]
        + ["*.log", "*.db", "*.sqlite", "*.pem", "*.key", "*.secret"]
        + ["bandit-report.json", "safety-report.json", "pip-audit-report.json"]
        + ["htmlcov/", ".coverage", ".pytest_cache/"]
        + ["pharmaintel-ui/dist/", "pharmaintel-ui/dist_backup/"]
    )

    category_order = [
        "Backend Source Code",
        "Frontend Source Code",
        "Configuration Files",
        "Docker & Infrastructure",
        "Documentation",
        "Tests",
        "Scripts",
        "CI/CD",
        "Monitoring",
    ]

    with open(manifest_path, "w", encoding="utf-8") as mf:
        mf.write("=" * 70 + "\n")
        mf.write("  PharmaIntel Package Manifest\n")
        mf.write("=" * 70 + "\n\n")

        mf.write(f"Packaging Timestamp : {timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n")
        mf.write(f"Project Version     : {version}\n")
        mf.write(f"Archive Filename    : {zip_path.name}\n")
        mf.write(f"Archive Size        : {human_size(zip_size)} ({zip_size} bytes)\n")
        mf.write(f"SHA-256 Hash        : {sha256_hash}\n")
        mf.write(f"Total File Count    : {len(files)}\n")
        mf.write(f"Total Uncompressed  : {human_size(total_uncompressed)} ({total_uncompressed} bytes)\n")
        mf.write(f"Compression Ratio   : {(1 - zip_size / total_uncompressed) * 100:.1f}%\n" if total_uncompressed > 0 else "Compression Ratio   : N/A\n")
        mf.write("\n")

        mf.write("-" * 70 + "\n")
        mf.write("  Excluded Directories/Patterns\n")
        mf.write("-" * 70 + "\n")
        for p in excluded_patterns:
            mf.write(f"  - {p}\n")
        mf.write("\n")

        mf.write("-" * 70 + "\n")
        mf.write("  Categorized File List\n")
        mf.write("-" * 70 + "\n")
        for cat in category_order:
            cat_files = categorized.get(cat, [])
            if not cat_files:
                continue
            mf.write(f"\n  [{cat}] ({len(cat_files)} files)\n")
            mf.write("  " + "-" * 50 + "\n")
            for arc_name, size in cat_files:
                mf.write(f"    {arc_name}  ({human_size(size)})\n")

        if warnings:
            mf.write("\n" + "-" * 70 + "\n")
            mf.write("  Warnings & Errors\n")
            mf.write("-" * 70 + "\n")
            for w in warnings:
                mf.write(f"  WARNING: {w}\n")

        mf.write("\n" + "=" * 70 + "\n")
        mf.write("  End of Manifest\n")
        mf.write("=" * 70 + "\n")

    with open(hash_path, "w", encoding="utf-8") as hf:
        hf.write(f"{sha256_hash}  {zip_path.name}\n")

    print(f"      Manifest : {manifest_path.name}")
    print(f"      Hash     : {hash_path.name}")

    print("\n" + "=" * 60)
    print("  Packaging Complete!")
    print("=" * 60)

    print(f"\nGenerated files:")
    print(f"  1. {zip_path.name}  ({human_size(zip_size)})")
    print(f"  2. {manifest_path.name}")
    print(f"  3. {hash_path.name}")

    print(f"\n--- Transfer Guide ---\n")
    print("Files to transfer:")
    print(f"  - {zip_path.name}")
    print(f"  - {hash_path.name}")
    print(f"  - {manifest_path.name}")
    print()
    print("Recommended transfer methods:")
    print("  - SCP:      scp PharmaIntel_v*.zip PharmaIntel_v*.sha256 PharmaIntel_v*_MANIFEST.log user@host:/target/path/")
    print("  - SFTP:     sftp user@host (then put <files>)")
    print("  - rsync:    rsync -avP PharmaIntel_v* user@host:/target/path/")
    print("  - Cloud:    Upload to S3/GCS/Azure Blob via console or CLI")
    print()
    print("Target platform verification:")
    print(f"  python scripts/verify_package.py {zip_path.name}")
    print()
    print("Post-extraction setup steps:")
    print("  1. unzip PharmaIntel_v*.zip -d PharmaIntel")
    print("  2. cd PharmaIntel")
    print("  3. python -m venv .venv && source .venv/bin/activate  (or .venv\\Scripts\\activate on Windows)")
    print("  4. pip install -r requirements.txt")
    print("  5. cp .env.example .env  (then edit .env with actual secrets)")
    print("  6. cd pharmaintel-ui && npm install  (or pnpm install)")
    print("  7. npm run build  (or pnpm build)")
    print("  8. docker-compose up -d  (for containerized deployment)")
    print()


if __name__ == "__main__":
    main()
