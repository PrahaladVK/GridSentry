# Changelog

All notable changes to GridSentry are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Planned

- Move the readings from SQLite to a production time-series database

## [1.1.1] - 2026-12-14

### Fixed

- On Windows, the desktop app could fail to start its forecasting engine right after an update,
  when the old data folder was still briefly in use. The engine now swaps the old and new data
  folders instead of deleting one and creating it again
- Desktop builds of versions before 1.0.0 picked up the newest scikit-learn, which fails to import
  once frozen. They now use 1.5.2, like later versions

## [1.1.0] - 2026-12-14

### Added

- A desktop app for Windows, macOS (Apple Silicon) and Linux, with the backend and trained models
  built in, so it needs no Python or Node. It shows a loading screen while the forecasting engine
  starts, then the dashboard, and stops the engine when it closes. Installers: `.exe` and `.msi` on
  Windows, `.dmg` on macOS, `.AppImage` and `.deb` on Linux
- In-app updates: the app checks GitHub for a new version when it starts, and from Help > Check
  for updates. Updates are signed and checked before they're installed
- Opening the app while it's already running brings up the open window
- Report downloads open in the browser from the desktop app
- A release workflow that builds and signs the installers on all three systems, and can add them to
  older versions too

### Fixed

- `statsmodels` failed to import on new installs because scipy wasn't pinned and scipy 1.16 removed
  something it uses. scipy is now pinned to 1.14.1

## [1.0.1] - 2026-12-14

### Changed

- `run.sh` now works properly on macOS and Linux. It picks a supported Python (3.10 to 3.12), says
  what to install when OpenMP or `python3-venv` is missing, points Intel Mac users to Docker,
  installs the CPU-only PyTorch on Linux, opens the dashboard in the browser, and stops both servers
  on Ctrl+C. It and the Docker entrypoint are now marked executable in git
- The README covers setup on Windows, macOS and Linux, including the manual steps for each
- CI runs the backend tests on Windows, macOS and Linux, and starts the app with `run.sh` on macOS
  and Linux to check that the API and the dashboard come up
- The backend's forecast service is split into modules for readings, forecasts, training,
  anomalies, the live feed and saved models, and the model, alert and report code is broken into
  smaller functions with named thresholds
- The Model Lab and Reports pages share one table component and one set of number formatters
- Backend lint and formatting with Ruff, and dashboard formatting with Prettier, both checked in CI
- The model training notebook now matches the app: the autoencoder uses the same five consumption
  channels and severity rules, and new sections benchmark ARIMA, SVR and LightGBM and run an XGBoost
  feature ablation. Both notebooks were re-run, so their saved outputs match the Model Lab
- The preprocessing notebook writes the same columns as the backend and checks that the four zones add
  up to the house total
- Screenshots refreshed, and a Reports & Alerts screenshot added

## [1.0.0] - 2026-10-12

### Added

- Comparison models: ARIMA(2,0,1), SVR and LightGBM are trained next to the ensemble and scored on
  the same validation window as XGBoost, the GRU, the ensemble and naive persistence. Results are
  stored per floor and horizon, served at `GET /forecast/benchmark` and shown in the Model Lab
- Alert dispatcher: new high-severity anomalies are sent by email (SMTP) and/or SMS (webhook), with
  one alert per floor per cooldown window and an hourly cap for the building. Every attempt is
  kept in an alert log (`/alerts`, `/alerts/settings`, `/alerts/test`, `/alerts/dispatch`)
- Report builder: weekly summary of consumption against the previous week, anomalies, forecast
  accuracy and current models, as JSON, CSV or PDF (`/reports/weekly`), saved automatically every
  Monday at 06:00 and on demand (`/reports/generate`, `/reports/saved`)
- Reports & Alerts page in the dashboard with downloads, the weekly table and the alert log
- Dockerfiles for the backend and frontend and a `docker-compose.yml` that seeds itself on first start
- `GRIDSENTRY_CORS_ORIGINS`, `VITE_API_URL` and the alert settings as environment variables
- 22 more backend tests (74 in total) for the comparison models, the dispatcher and the reports

### Changed

- Training now also benchmarks the comparison models, so a full retrain takes a little longer
- First stable release: every feature planned in the project proposal is now implemented, apart from
  the production time-series database
- Version bumped to 1.0.0 across the API, frontend and README

## [0.3.0] - 2026-10-05

### Added

- A pytest suite for the backend covering the metrics, feature engineering, the zone split, the
  anomaly detector, the ensemble and the REST API (52 tests, about 20 seconds, no network needed)
- `GRIDSENTRY_ARTIFACTS_DIR` to point the database and saved models somewhere other than
  `backend/artifacts`
- CI now installs the dev requirements and runs the tests

### Changed

- API startup and shutdown moved to a FastAPI lifespan handler, since `on_event` is deprecated
- A failed model save is now logged instead of being silently ignored
- `seed.py` prints a start command that works on every platform
- Version bumped to 0.3.0 across the API, frontend and README

## [0.2.0] - 2026-09-15

### Added

- Standalone Colab/Jupyter notebook (`notebooks/GridSentry_Preprocessing.ipynb`) documenting the
  raw-data download, hourly resampling, and zone-split preprocessing, with a full exploratory data
  analysis (distributions, correlation matrix, diurnal/weekly patterns), saving its output to
  `notebooks/data/processed/gridsentry_readings.csv`
- A second notebook (`notebooks/GridSentry_Model_Training.ipynb`) that trains the same GRU +
  XGBoost ensemble and control-chart + autoencoder anomaly detector the app uses, for every floor
  and horizon, real SHAP explainability, and compares the results against the base paper's
  published Table 8 - including a diagnostic experiment forecasting the reconstructed real
  whole-building total (removing the synthetic per-zone split noise) to test how much of the
  accuracy gap is a scale/noise artifact versus a genuine modeling gap
- MSE, R², and adjusted R² alongside RMSE/MAE/MAPE for every trained model, matching the
  full metric set the base paper (Anan et al., 2024) reports
- A live Model Lab comparison table against the base paper's Model A/B/C results
- Anomaly detection evaluation via synthetic spike injection, scored with precision/recall/F1
- `run.ps1` / `run.sh` - one-command setup and launch for the whole stack
- A simple/advanced toggle on the Model Lab page so non-technical users see plain-language
  summaries by default

### Changed

- `ModelRun` records now track which floor and horizon they were trained for

## [0.1.0] - 2026-09-13

### Added

- FastAPI backend serving forecasts, anomalies, recommendations, and model runs
- GRU + XGBoost ensemble forecasting with SHAP explainability, benchmarked
  against a naive-persistence baseline
- Control-chart + autoencoder anomaly detection with severity escalation
- Real-dataset pipeline built on the UCI Appliances Energy Prediction dataset,
  split into four zones by real per-room sensor activity
- Nightly retraining, periodic anomaly rescans, and a live-ingestion tick
  via APScheduler
- React + Recharts dashboard: live consumption, forecast explorer, anomaly
  watch, recommendations, and model lab pages
- CI workflow for backend import checks and frontend lint/build
