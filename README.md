# AquaWatch — Cross-Modal Citizen-Science Water-Quality Triage

**Final presentation:** [Open the local dashboard](http://localhost:8002/dashboard/) or [submit a photo](http://localhost:8002/dashboard/report.html). The [presentation and deployment guide](docs/PRESENTATION_AND_DEPLOYMENT.md) includes the demo sequence, private deployment instructions, corrected benchmark and model improvement plan.

AquaWatch monitors urban water-body health from two complementary signals:

1. Citizens upload a geotagged photo and describe what they saw. DINOv2 suggests a review priority when the two most likely classes are sufficiently separated. Ambiguous reports are marked for human review. A separate visual indicator index summarizes image features.
2. The app estimates apparent Forel–Ule colour on usable central image pixels. On held-out EyeOnWater lakes and phone models, 32 of 52 issued readings were within one observer class (58 submissions). The separate floating-waste and vegetation detector returns labelled boxes on the photo.
3. A background satellite check adds a dated chlorophyll-related observation when available. High review priority or a citizen report of fish kill, oil spill or industrial discharge can create an inspection draft for operator review.

On 154 duplicate-filtered photos from 38 lakes, DINOv2 agreed with the human priority label on 75 photos when forced to choose. With the presentation uncertainty threshold, it assigned 39 priorities and matched 23 of them. Field validation is pending. See the [current model and reproduction instructions](docs/PRESENTATION_AND_DEPLOYMENT.md#improving-the-model).

## Satellite corroboration verdict

Each report is enriched asynchronously with a satellite verdict:

| Field | Meaning |
|---|---|
| `status` | processing → done / unavailable / error |
| `ndci` | mean NDCI over water pixels (chlorophyll proxy) |
| `exceeds_clean_baseline` | NDCI above the clean-reference baseline (≈0.0155) |
| `spatial_confidence` | high / medium / low (buffer at which water was found) |
| `mode` | `cached_lake` (Tracked Lake) or `on_demand_point` (Dynamic Point Buffer) |
| `corroboration` | elevated / watch / nominal / unavailable |

The satellite signal is **not** probabilistically fused with the classifier (blending a chance-level signal adds noise); it is a complementary, independent layer. Anomaly scoring is **relative** (vs clean references / own history), never absolute mg/m³.

## Tech stack

| Component | Technology |
|---|---|
| Backend | FastAPI + OpenCV + PyTorch |
| ML models | EfficientNet-B0 + YOLOv8n-seg |
| Satellite | Google Earth Engine (`earthengine-api`), Sentinel-2 L2A |
| Database | PostgreSQL 15 + PostGIS 3.3 |
| Dashboard | Vanilla HTML/JS + Leaflet.js |
| Mobile | Flutter 3.x |
| Container | Docker Compose (DB only) |

## Quick start

On Windows with the Python dependencies installed and Docker running, use `.\start_demo.ps1` from the repository root to start PostGIS, the API and the dashboard. Open http://localhost:8002/dashboard/.

### Prerequisites
- Python 3.10 or 3.11 for the pinned backend dependencies
- Docker Desktop (PostgreSQL/PostGIS)
- Flutter SDK 3.x (mobile app)
- A Google Earth Engine project (for the satellite layer)

### 1. Start the database
```bash
docker compose up -d          # PostGIS on port 5433
```

### 2. Install dependencies
```bash
cd backend
pip install -r requirements.txt
```

The optional EfficientNet classifier uses PyTorch, torchvision, and Pillow with a trained checkpoint at `backend/models/efficientnet_water_quality.pt`. This checkout was tested with torch 2.5.1 and torchvision 0.20.1. Without the classifier the API uses the seven CV factors.

### 3. Start the backend
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8002
```
API docs: http://localhost:8002/docs  (tables auto-create on startup)

### 4. (Optional) Satellite layer — Google Earth Engine
The ground pipeline works without this; the satellite verdict simply returns `unavailable` until configured.

1. Create a GEE-enabled Google Cloud project and a **service account** with roles **Service Usage Consumer** + **Earth Engine Resource Writer**.
2. Download its JSON key to `backend/keys/` (any filename — it is auto-detected; the folder is git-ignored).
3. Precompute the tracked-lake NDCI series:
   ```bash
   cd backend
   python scripts/sentinel_ndci_timeseries.py --project <YOUR_GEE_PROJECT_ID>
   ```

### 5. Open the dashboard
```bash
cd dashboard
python -m http.server 8080
```

### 6. Run the mobile app
```bash
cd mobile
flutter pub get
flutter run
```
The Android emulator uses the host API automatically. On a physical phone connected to the same network, run `flutter run --dart-define=API_BASE_URL=http://<LAN_IP>:8002/api/v1`. Start Flutter in the `mobile` directory.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/analyze-water` | Submit photo; returns `201` + `status: processing_satellite`; dispatches async satellite enrichment |
| GET | `/api/v1/reports/{id}` | Single report incl. `satellite_verdict` (poll until `status == done`) |
| GET | `/api/v1/reports` | List recent reports with satellite verdicts |
| GET | `/api/v1/water-bodies` | List water bodies with risk |
| GET | `/api/v1/water-bodies/{id}` | Water body detail |
| GET | `/api/v1/water-bodies/{id}/history` | Risk score history |
| GET | `/api/v1/water-bodies/{id}/reports` | Reports for a water body (with satellite verdict) |
| GET | `/api/v1/health` | Health check |

## Datasets

| Dataset | Size | Labels | Role | License |
|---|---|---|---|---|
| EyeOnWater | 22,376 (good/bad) | colour-photo suitability | EfficientNet training | research-use (not redistributed) |
| Indian benchmark (`local_benchmark`) | 200 | 3-class severity + consensus | grouped development and review-head training | image provenance to document |
| Pollution-type set | 223 (8 categories) | pollution type | CV-detector validation | **CC, attributed** |
| River segmentation (Roboflow) | 949 | clean/turbid/polluted + masks | YOLO training | CC-BY-4.0 |

Bulk image datasets, trained weights (`.pt`), and generated `reports/` are git-ignored (size + image licensing); regenerate them with the scripts below.

## Project structure

```
aquawatch/
├── backend/
│   ├── app/
│   │   ├── api/            reports.py (+ async satellite enrichment), water_bodies.py
│   │   ├── models/         SQLAlchemy ORM (report incl. satellite_* columns)
│   │   ├── schemas/        Pydantic schemas
│   │   ├── services/       cv_analysis, risk_scoring, yolo_detector,
│   │   │                   satellite.py (cached + on-demand NDCI)
│   │   └── main.py         startup + idempotent column migration
│   ├── scripts/            calibration, ablation, sentinel time-series,
│   │                       manuscript-asset exporter, leakage audit
│   ├── datasets/           target_lakes.geojson, benchmark CSV (images ignored)
│   ├── keys/               GEE service-account key (git-ignored)
│   └── reports/            generated figures/metrics (git-ignored)
├── dashboard/              Leaflet map + satellite verdict badges
├── mobile/                 Flutter app (polls report satellite verdict)
├── docs/                   METHODOLOGY.md, PROJECT_BRIEF.md
└── docker-compose.yml
```

## Reproducing the research

```bash
cd backend
python phash_group_split.py                         # de-leak EyeOnWater (group-aware)
python train_efficientnet_group_aware.py            # train classifier on clean split
python scripts/ablation_harness.py --benchmark local # ablation table
python scripts/calibrate_threshold.py               # 5-fold Youden recalibration + OOD gap
python scripts/sentinel_ndci_timeseries.py --project <ID>  # Sentinel-2 NDCI series
python scripts/export_manuscript_assets.py          # figures + Table 1 → reports/
```

## Documentation

- [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) — full methodology, datasets, experiments, results, limitations, reproducibility.
- [`backend/BASELINE.md`](backend/BASELINE.md) — frozen baseline contract.

## License

CC BY 4.0 (documentation & derived figures), MIT (code). Training/benchmark images retain their original licenses and are not redistributed here.
