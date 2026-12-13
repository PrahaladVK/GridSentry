# GridSentry

![version](https://img.shields.io/badge/version-1.0.1-ffb703) ![license](https://img.shields.io/badge/license-MIT-3a86ff)

Energy use forecasting for buildings, built as my capstone project at MIT-WPU.

GridSentry predicts how much electricity each floor of a building will use 1 hour, 24 hours and 7 days
ahead, flags unusual spikes, and shows it all on a web dashboard. The forecasts come from a GRU and
an XGBoost model blended together. Spikes are found with a control chart and an autoencoder. The
backend is FastAPI over SQLite and the dashboard is React.

| Dashboard | Forecast Explorer |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Forecast Explorer](docs/screenshots/forecast.png) |

| Anomaly Watch | Model Lab |
|---|---|
| ![Anomaly Watch](docs/screenshots/anomalies.png) | ![Model Lab](docs/screenshots/model-lab.png) |

| Recommendations | Reports & Alerts |
|---|---|
| ![Recommendations](docs/screenshots/recommendations.png) | ![Reports & Alerts](docs/screenshots/reports.png) |

## Data

It uses the public [UCI Appliances Energy Prediction](https://doi.org/10.24432/C5VC8G) dataset, which
is one real house in Belgium from January to May 2016. The house has a single meter, so I split it
into four zones using each zone's own room sensors: Kitchen & Living, Utility & Office, Bath &
Ironing, and Bedrooms. Occupancy is estimated from those sensors, not measured. The house has no
HVAC or elevator, so those columns are 0.

After the real data runs out, a scheduled job keeps the dashboard moving by replaying each floor's
readings from a week earlier with a little noise added.

The [preprocessing notebook](notebooks/GridSentry_Preprocessing.ipynb) does the same download,
hourly resample and zone split as the app, with some exploratory analysis. The
[training notebook](notebooks/GridSentry_Model_Training.ipynb) trains the same models, compares them
with ARIMA, SVR, LightGBM and a "same as last hour" baseline, and checks the results against the base
paper (Anan et al., 2024). Both run in Colab or Jupyter in about 10 minutes on a laptop CPU.

## What's in it

- Forecasting with a GRU + XGBoost ensemble and SHAP explanations (`backend/app/models/`)
- ARIMA, SVR, LightGBM and persistence scored on the same data for comparison
- Anomaly detection with a control chart and an autoencoder (`backend/app/anomaly/`)
- Energy saving tips based on each floor's own history
- Email or SMS alerts for high-severity anomalies, rate limited per floor and per hour
- A weekly PDF or CSV report, saved every Monday at 06:00
- Nightly retraining and regular anomaly scans (APScheduler)
- A React + Recharts dashboard (`frontend/src`)

There's an [architecture diagram](docs/GridSentry-Architecture.png) in `docs/`.

## Running it

You need Python 3.10, 3.11 or 3.12 and Node.js 20 or newer. It runs on Windows, Linux and Apple
Silicon Macs. On Intel Macs, use Docker (below), because the version of PyTorch it uses has no
build for them.

On Windows:

```powershell
./run.ps1
```

On macOS or Linux:

```bash
./run.sh
```

On a Mac, install OpenMP first with `brew install libomp`. XGBoost and LightGBM need it. On
Debian or Ubuntu you may also need `sudo apt install python3-venv`.

The script creates a virtual environment, installs everything, downloads the data, trains the
models (a few minutes the first time), then starts the API and the dashboard and opens
`http://localhost:5173`. Running it again skips what's already done. The API docs are at
`http://127.0.0.1:8000/docs`.

<details>
<summary>Doing the steps by hand</summary>

Backend, on macOS or Linux:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Backend, on Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python seed.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On Linux, `pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu` before the
requirements saves a few GB, since the models train on the CPU anyway.

Dashboard, in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

</details>

## Docker

```bash
docker compose up --build
```

This works the same on every OS. The dashboard is at `http://localhost:8080` and the API at
`http://localhost:8000`. The first start downloads the data and trains the models into the
`gridsentry-data` volume, which takes a few minutes.

## Tests and checks

With the backend's virtual environment active:

```bash
cd backend
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
python -m pytest
```

The tests use a throwaway database and need no network, so they don't touch your data. For the
dashboard, run `npm run lint`, `npm run format:check` and `npm run build` in `frontend`. CI runs all
of these, the backend on Windows, macOS and Linux, and also starts the app with `run.sh` on macOS
and Linux to make sure it comes up.

## Configuration

All optional, set as environment variables.

| Variable | Default | What it does |
|---|---|---|
| `GRIDSENTRY_ARTIFACTS_DIR` | `backend/artifacts` | Where the database, models and reports are kept |
| `GRIDSENTRY_CORS_ORIGINS` | none | Extra comma-separated origins allowed to call the API |
| `GRIDSENTRY_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_FROM` | none, port 587 | SMTP server for alert emails |
| `GRIDSENTRY_ALERT_EMAIL_TO` | none | Comma-separated alert recipients |
| `GRIDSENTRY_SMS_WEBHOOK_URL`, `GRIDSENTRY_SMS_TO` | none | An HTTP endpoint that sends texts (gets JSON `{to, message}`), and the numbers to text |
| `GRIDSENTRY_ALERT_COOLDOWN_MIN` | `60` | Minutes before the same floor can alert again |
| `GRIDSENTRY_ALERT_MAX_PER_HOUR` | `6` | Most alerts the building can send in an hour |
| `VITE_API_URL` | `http://127.0.0.1:8000` | The API address the dashboard calls, set at build time |

Without email or SMS settings, alerts still show up in the alert log on the Reports & Alerts page.

## More

[CHANGELOG.md](CHANGELOG.md) has the release history and [CONTRIBUTING.md](CONTRIBUTING.md) explains
how to contribute. GridSentry is MIT licensed, see [LICENSE](LICENSE).
