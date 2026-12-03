# Changelog

## 0.5.2 — 2026-12-03

### Fixed

- Provision MariaDB service accounts and grants during Compose startup using
  their existing environment files, with Admin grants applied after migration.

## 0.5.1 — 2026-12-03

### Fixed

- Remove the merged release branch through the release App after publishing
  the version tag from `main`.

## 0.5.0 — 2026-12-02

### Added

- Added the public deployment stack for Turnix, Turnix Admin and MariaDB.
  A one-shot migration service applies the schema before either application starts.
- Added separate environment files, persistent database and BOE archive volumes,
  loopback-only ports and container health checks.
- Added an optional BOE history publisher that opens and merges signed migration
  pull requests when the target repository's checks pass. The local
  `COMPOSE_PROFILES` setting selects the optional publisher in the shared stack.
- Documented deployment by Compose release tag and independent application
  image versions in both languages.
- Added CI, signed release promotion through the shared GitHub App, UTC
  changelog dating, version tags and release branch cleanup.
- Added a validated deployment-event receiver and SSH handoff for a coordinated
  deployer. Live VPS deployment requires separate enablement.
