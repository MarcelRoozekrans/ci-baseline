# Changelog

## [1.5.2](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.5.1...v1.5.2) (2026-12-14)


### Bug Fixes

* skip template content in the product-line library count ([e3b9c60](https://github.com/MarcelRoozekrans/ci-baseline/commit/e3b9c60ab326de3a9bec0d4cd1f807cfe3ddbb8c)), closes [#25](https://github.com/MarcelRoozekrans/ci-baseline/issues/25)

## [1.5.1](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.5.0...v1.5.1) (2026-12-11)


### Bug Fixes

* skip merge commits in the release-please parse check ([e3de51f](https://github.com/MarcelRoozekrans/ci-baseline/commit/e3de51f380bf28ac00203ef036f24a299c6e6ae9)), closes [#21](https://github.com/MarcelRoozekrans/ci-baseline/issues/21)

## [1.5.0](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.4.0...v1.5.0) (2026-12-10)


### Features

* report a reference to Themis.NET in the product-line job ([0279596](https://github.com/MarcelRoozekrans/ci-baseline/commit/02795965dc6b04884cf140d68bceccefbb61f311))

## [1.4.0](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.3.0...v1.4.0) (2026-12-10)


### Features

* add a product-line job to baseline.yml ([18d0fbf](https://github.com/MarcelRoozekrans/ci-baseline/commit/18d0fbf31d1755301e85867513952496447e251b))

## [1.3.0](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.2.0...v1.3.0) (2026-11-21)


### Features

* add an opt-in commit hygiene check to conventions.yml ([#13](https://github.com/MarcelRoozekrans/ci-baseline/issues/13)) ([7e2e372](https://github.com/MarcelRoozekrans/ci-baseline/commit/7e2e372310f06c316f6da6303361f24b2928cb8a))

## [1.2.0](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.1.0...v1.2.0) (2026-11-21)


### Features

* add an opt-in Semgrep job to baseline.yml ([#11](https://github.com/MarcelRoozekrans/ci-baseline/issues/11)) ([b42c3b2](https://github.com/MarcelRoozekrans/ci-baseline/commit/b42c3b2740959b6f644ee0f91a87a19165fb28a3))

## [1.1.0](https://github.com/MarcelRoozekrans/ci-baseline/compare/v1.0.0...v1.1.0) (2026-11-21)


### Features

* add conventions.yml with shared commitlint and a Markdown link check ([#9](https://github.com/MarcelRoozekrans/ci-baseline/issues/9)) ([d3b068c](https://github.com/MarcelRoozekrans/ci-baseline/commit/d3b068cd20551b06c9fb2e2bc3c40aab864cdc75))

## 1.0.0 (2026-11-03)


### Features

* add baseline reusable workflow with gitleaks, CodeQL, NuGetAudit and optional Trivy checks ([a5c7c1d](https://github.com/MarcelRoozekrans/ci-baseline/commit/a5c7c1da1c338fe6ecf42c99ee4ca768de7a4282))
* add coverage-gate action with an 80 percent floor and codecov policy check ([a5c7c1d](https://github.com/MarcelRoozekrans/ci-baseline/commit/a5c7c1da1c338fe6ecf42c99ee4ca768de7a4282))
* add history-scan workflow for a full-history gitleaks scan ([a5c7c1d](https://github.com/MarcelRoozekrans/ci-baseline/commit/a5c7c1da1c338fe6ecf42c99ee4ca768de7a4282))
* add sbom action that attaches a CycloneDX SBOM to the release ([a5c7c1d](https://github.com/MarcelRoozekrans/ci-baseline/commit/a5c7c1da1c338fe6ecf42c99ee4ca768de7a4282))


### Documentation

* add adoption guide ([a5c7c1d](https://github.com/MarcelRoozekrans/ci-baseline/commit/a5c7c1da1c338fe6ecf42c99ee4ca768de7a4282))
* add CI baseline design ([166bf6d](https://github.com/MarcelRoozekrans/ci-baseline/commit/166bf6d1df1d83c15bcc298a0e339683ebd948f9))
