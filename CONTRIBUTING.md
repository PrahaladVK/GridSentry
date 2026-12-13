# Contributing to GridSentry

Thanks for your interest in improving GridSentry. This is a student capstone
project, but issues and pull requests are welcome.

## Getting set up

Follow the "Running it" section of the [README](README.md) to get the
backend and frontend running locally.

## Project layout

- `backend/app/models/` — GRU + XGBoost forecasting ensemble and SHAP explainability
- `backend/app/anomaly/` — control-chart + autoencoder anomaly detection, and detector evaluation
- `backend/app/services/` — readings, forecasts, training, anomalies, live feed, recommendations, alerts and reports
- `backend/app/routers/` — the FastAPI REST endpoints
- `backend/app/metrics.py` — shared regression-metrics computation
- `backend/tests/` — pytest suite for the backend
- `notebooks/` — standalone preprocessing/EDA and model-training notebooks
- `desktop/` — the desktop app: the Tauri shell (`src-tauri/`), the backend's desktop entry point (`server.py`) and its build script (`build.py`)
- `frontend/src/pages/` — the six dashboard pages (`pages/models/` holds the Model Lab's tables)
- `frontend/src/components/` — shared UI components, including `DataTable`
- `frontend/src/format.js` — number formatting shared by the pages

## Making a change

1. Fork the repo and create a branch off `main`.
2. Keep changes focused — one logical change per pull request.
3. Match the existing style: descriptive names, small functions, plain
   modules on the backend rather than class hierarchies, and comments only
   where the reason for something isn't obvious from the code. Ruff and
   Prettier handle formatting (`ruff format .`, `npm run format`).
4. Run the checks the CI workflow runs before opening a PR:
   ```bash
   cd backend && ruff check . && ruff format --check . && python -m pytest
   cd frontend && npm run lint && npm run format:check && npm run build
   ```
5. Open a pull request describing what changed and why.

## Reporting bugs

Open an issue with steps to reproduce, what you expected, and what actually
happened. Include the floor/horizon combination and any relevant API
response if it's forecast- or anomaly-related.

## Code of conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).
