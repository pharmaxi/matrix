"""WP2-B adds review artifacts only; reject every unrelated tracked change."""
import json
import subprocess

BASE = '41aa89426033e90fe91ed66e90abec3e75e90452'
ALLOWED = {
    'reference_library/update_review.py',
    'reference_library/web/update_review.html',
    'tests/unit/test_update_review.py',
    'scripts/demo_update_review.py',
    'scripts/check_review_browser.py',
    'scripts/verify_update_review_baseline.py',
    '.github/workflows/reference-update-review.yml',
    'docs/REFERENCE_UPDATE_REVIEW.md',
    'docs/REFERENCE_UPDATE_REVIEW_VALIDATION_20261001.md',
}

if __name__ == '__main__':
    changed = set(subprocess.check_output(['git','diff','--name-only',BASE,'--'],text=True).splitlines())
    if changed - ALLOWED:
        raise SystemExit('WP2-B changed protected paths: '+', '.join(sorted(changed-ALLOWED)))
    print(json.dumps({'baseline':BASE,'allowed_changed_paths':sorted(changed),
                      'originals_catalog_prior_navigation_and_updater_unchanged':True,
                      'clinical_approval':False},indent=2))
