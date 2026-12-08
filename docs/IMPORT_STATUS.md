# Repository initialization snapshot

Date: 2026-09-27

This imports the current PharmaIntel development snapshot into `pharmaxi/matrix`, based on remote `main` commit `54f06fde7e6c545a8de3ec8ecdc950d0d598f6ef`. The original local checkout is on `882a3a40208dc580e83be9d89af6d5881dcdf9e9` and contains uncommitted development work. The histories are unrelated, so this PR imports current files as a new commit without publishing the old local history.

## Scope

- Imported 470 existing source, test, documentation, frontend and deployment configuration files.
- Preserved source tools referenced by CI/docs and the Grafana configuration.
- Included six existing frontend `src/lib` and `src/data` files that old global ignore rules had hidden.
- Excluded real environment files, credentials, downloaded regulatory documents, caches, generated reports, databases, logs, screenshots, local settings, dependencies and release archives. `.env.example` retains empty API-key fields.
- Replaced credential-like values in two historical documents with placeholders in the publication copy.
- Updated the clone URL, clarified ignore rules and removed the unverified historical test-count badge.
- Original source files and Git working-tree status were verified unchanged.

## Validation

- All 279 imported Python files passed Python 3.13.5 parsing with `tokenize.open` and `ast.parse`; this does not execute the application.
- TypeScript application and Vite configuration checks passed using existing local frontend dependencies; no dependency installation was performed.
- Credential-pattern scans found no remaining candidates under the patterns checked. This scoped scan is not a comprehensive security certification.
- The npm lockfile root dependency declarations match `package.json`.

## Known limitations

- `git diff --cached --check` reports inherited whitespace errors in the imported snapshot. Source formatting was preserved instead of making broad formatting edits during initialization.

- Frontend production bundling failed: `Could not resolve entry module "@radix-ui/react-dropdown-menu"`. Existing Vite manual-chunk configuration references this unavailable package.
- `pnpm-lock.yaml` is stale: 27 extra direct dependencies, nine missing development dependencies and two version-spec differences. CI uses `pnpm install --frozen-lockfile`, so frontend CI installation is expected to fail; a clean installation was not run.
- The original Python virtual environment points to a missing Python 3.12 installation. Available runtimes lack backend test dependencies; backend unit/integration tests were not run.
- Browser interaction, live source requests, report correctness and production deployment were not validated.

Keep this PR as a draft until existing dependency/build issues and required runtime checks are addressed. No merge or deployment is part of this import.
