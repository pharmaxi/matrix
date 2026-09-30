"""WP2-C may add only the listed handoff-package paths; preserve prior layers."""
import json
import subprocess

BASE = '9cfcb1cf9409b8dd2b8cd0749dc9630b018e9c15'
ALLOWED = {
    'reference_library/release_package.py', 'tests/unit/test_release_package.py',
    'scripts/check_release_browser.py', 'scripts/verify_release_baseline.py',
    'requirements-release.txt', '.github/workflows/reference-release-package.yml',
    'docs/REFERENCE_RELEASE_PACKAGE.md', 'docs/REFERENCE_RELEASE_PACKAGE_VALIDATION_20261001.md',
}

def main():
    changed = set(subprocess.check_output(['git','diff','--name-only',BASE,'--'],text=True).splitlines())
    if changed - ALLOWED:
        raise SystemExit('WP2-C changed protected paths: '+', '.join(sorted(changed-ALLOWED)))
    untracked = set(subprocess.check_output(['git','ls-files','--others','--exclude-standard'],text=True).splitlines())
    # Test evidence is outside the checkout; do not silently ignore arbitrary new files.
    if untracked:
        raise SystemExit('Untracked files in protected checkout: '+', '.join(sorted(untracked)))
    print(json.dumps({'baseline':BASE,'changed_paths':sorted(changed),
                      'prior_layers_and_reference_data_unchanged':True,'authorized':False},indent=2))

if __name__ == '__main__':
    main()
