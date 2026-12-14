# Presentation and deployment

## Present from the laptop

On Windows, double-click `Launch AquaWatch Demo.cmd` in the repository root. It starts Docker Desktop if needed, starts PostGIS and opens the local photo form when the API reports healthy. Keep the launcher window open during the presentation.

Run `.\start_demo.ps1` in the repository root with Docker Desktop running. Open http://localhost:8002/dashboard/ and choose **Submit a photo**. Choose the lake where the photo was taken, or enter coordinates. Select a JPEG or PNG and choose **Analyze and save report**. Each submission creates a real report in the local database.

For a rehearsal with the bundled test photo, explicitly describe the coordinates as a demonstration. The image at `backend/test_images/algae.jpg` has no verified capture location. Choosing Bellandur Lake demonstrates the cached satellite lookup. The cached observation comes from the historical monthly series; the check time is the time of report processing. Map tiles and on-demand satellite checks need internet access. The submission page, map markers, and cached series work locally.

The presentation shows suggested review priority or a request for human review. The numeric visual indicator index summarizes photo features. Apparent Forel-Ule colour is shown only when the central crop provides a usable hue. Satellite NDCI is a separate, dated chlorophyll-related observation.

## Participate as a citizen

Start the laptop server with `.\start_demo.ps1` at the project root. From the same Wi-Fi network a participant can open `http://<laptop-Wi-Fi-IP>:8002/dashboard/report.html` in a phone browser, choose a photo and enter its coordinates. The service must be reachable on port 8002. The phone browser and native app submit to the same citizen report API.

For the native app, connect an Android phone with USB debugging enabled, run `flutter devices`, then run these commands from the repository root:

```powershell
cd mobile
flutter pub get
flutter run -d <device-id> --dart-define=API_BASE_URL=http://<laptop-Wi-Fi-IP>:8002/api/v1
```

Choose **Report Water Quality** and **Open Camera**. Take the photo at the water body and allow location access. For an older gallery photo, enter its original coordinates or explicitly choose GPS if standing at the original site. Select the issue, add optional notes, and submit. The result screen polls the satellite verdict. High review priority and citizen reports of fish kills, oil spills or industrial discharges generate a draft for the water authority responsible for the location. Live delivery requires a verified recipient, operator confirmation, enabled delivery, and configured SMTP.

## Deploy the service privately

Use `compose.deploy.yml` on a Docker host. Set and retain two distinct high-entropy secrets, `AQUAWATCH_DB_PASSWORD` (hexadecimal for inclusion in a database URL) and `AQUAWATCH_OPERATOR_TOKEN`, in the environment or the deployment secret manager. Run:

```sh
docker compose -f compose.deploy.yml up --build -d --wait
```

The dashboard is at http://127.0.0.1:8012/dashboard/. The local ingress limits uploads to 11 MB including form data and 10 submissions per minute per client with a burst of five. The API runs as a non-root user. PostGIS uses a persistent volume on the private container network. The health check queries Postgres. Pending satellite checks older than two minutes are picked up after restarts. Operator routes require the `X-Operator-Token` header. Alerts start in dry-run mode. The base serving image assigns human review and starts with an empty database. The host presentation also has the local EfficientNet checkpoint, lake catalog and historical satellite cache. To enable cached satellite lookup in a deployment, mount a reviewed monthly CSV read-only at `/srv/backend/reports/sentinel_ndci_monthly.csv` and populate the corresponding named lakes. Keep service-account credentials out of the image.

For private hosting with the trained review model, place the exported checkpoints at `backend/models/dinov2-small/review.pt` and `backend/models/river_debris/detector.torchscript` and run `docker compose -f compose.deploy.yml -f compose.model.yml up --build -d --wait`. The overlay installs CPU PyTorch and mounts the checkpoint read-only.

For public access, the deployment still needs an HTTPS endpoint that preserves client identity for the rate limiter, access controls for reporter details, a retention policy, and backups with a tested restore. Choose a domain and hosting account before exposing the service. For a mobile release, configure the HTTPS API URL with `--dart-define=API_BASE_URL=...`, sign the build with the release owner’s keys, and exercise photo and location permissions on real devices.

Run `python backend/scripts/smoke_deployment.py --with-model` to repeat the isolated upload, operator-access, restart and backup-restore checks on port 18012. It uses a separate Compose project and removes its test volume afterward.

## Improving the model

The target here is agreement with a human low/moderate/high visual review label. The 200 records contain only 170 distinct file hashes. Fourteen exact-duplicate groups name more than one water body. Treat those location labels as disputed until the source is checked.

The evaluation removes every member of any pair within 6 bits on a 64-bit perceptual hash. This excludes 46 rows and leaves 154 photos across 38 recorded water bodies. Each test fold holds out entire water bodies. Scaling and model fitting happen within the training folds. A class-balanced logistic model uses the seven existing CV contributions. The DINOv2 presentation head is refit on the 154 eligible photos.

| Method | Three-class accuracy | Balanced accuracy | High-priority recall |
|---|---:|---:|---:|
| Existing runtime with local EfficientNet checkpoint | 27.3% | 33.2% | 41/42 |
| Seven-factor score alone | 29.2% | 28.3% | 1/42 |
| Visual-factor review priority | 35.1% | 36.2% | 20/42 |
| Frozen DINO + trained review head | 46.1% | 46.7% | 22/42 |
| Frozen DINOv2 + trained review head (forced prediction) | 48.7% | 49.2% | 23/42 |
| Always predict low (largest class) | 38.3% | 33.3% | 0/42 |

DINOv2 correctly classified 27/59 low, 25/53 moderate and 23/42 high cases when forced to choose. A 0.15 gap between the two largest model probabilities assigned 39/154 predictions, of which 23 agreed with reviewers. The remaining 115 went to human review. Of 42 high-labelled photos, four received high priority, three received another priority and 35 were deferred. The filtered benchmark was used for development. These results measure agreement with visual labels. A new set of sites with verified field observations is needed to measure environmental detection performance.

1. Reconcile the repeated photos against their original sources. Record verified lake, capture date, rights, and capture session. Quarantine conflicting labels or locations.
2. Collect new field photos across seasons, devices, sites and lighting. Include clear-looking polluted water, muddy unpolluted water, glare, banks, and non-water images. Have independent reviewers label visible evidence and record disagreement. If the intended target is chemical or microbial quality, collect paired field or laboratory measurements.
3. Reserve entire new sites and later capture dates before model selection. Compare the current candidates with water-region cropping and a locally fine-tuned classifier. Record per-class recall, false alerts per 100 submissions, and uncertainty on the held-out sites.
4. Agree with reviewers on the acceptable missed-high rate and review volume. Measure a decision to abstain on ambiguous photos. Promote a model only after a prospective evaluation meets those targets.

### Reproduce the presentation model

From `backend`, supply the local benchmark CSV and its image directory. Use Python 3.11 with torch 2.5.1, torchvision 0.20.1, transformers 4.46.3, scikit-learn, ImageHash and Pillow. The script embeds each photo using the frozen encoder, combines the class token and pooled patch tokens, then fits a balanced logistic head with regularization selected within the training lakes.

```sh
python -c "from huggingface_hub import snapshot_download; snapshot_download('facebook/dinov2-small', revision='ed25f3a31f01632728cabb09d1542f84ab7b0056', allow_patterns=['config.json','preprocessor_config.json','model.safetensors'], local_dir='models/dinov2-small')"
python scripts/train_dinov2_review.py --export models/dinov2-small/review.pt
python test_model_flow.py
```

For a diverse annotation queue, the earlier DINO workflow uses its own frozen encoder:

```sh
python -c "from huggingface_hub import snapshot_download; snapshot_download('facebook/dino-vits16', revision='abe3b354cb6a9b6f146096b14a4a9d7eecbcb4bd', allow_patterns=['config.json','preprocessor_config.json','pytorch_model.bin'], local_dir='models/dino-vits16')"
python scripts/evaluate_self_supervised.py --queue-from datasets/IndianWaterDataset/clean_water_pollution_dataset --budget 24 --output reports/citizen_review_queue.csv
```

Restart the server after exporting a head. The queue command clusters images by visual similarity and selects one representative per cluster for a human to label. A cluster ID carries no severity meaning. Inspect more than one member before generalizing any finding. Use separately consented, rights-cleared photos for a future citizen training collection; the current report endpoint stores derived results and report metadata.

### Field validation of apparent colour

On 1 December 2026 we retrieved 58 public EyeOnWater photographs from 2025–2026. Each had an observer-selected reading from 1 to 21 and a phone model. Observation coordinates fell inside eight named Natural Earth lake polygons. The cohort includes 18 phone models. We used the observer's selection as the reference. Natural Earth boundaries exclude shoreline points outside the polygons. The cohort is geographically uneven and has no Indian lake. [EyeOnWater observation protocol](https://www.mdpi.com/2072-4292/8/11/879) · [Natural Earth lakes](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-lakes/)

For each test lake, we excluded every record from that lake and every phone model present there from fitting. On the remaining usable photos we estimated the median reference-minus-photo hue for each lake, then took the median across lakes. Holding out phone models is stricter than holding out only individual handsets of the same model. No observed pair was removed by the near-duplicate check.

| End-to-end apparent colour result | Previous | Lake-balanced hue correction |
|---|---:|---:|
| Readings issued | 52/58 | 52/58 |
| Within one observer class among issued readings | 28/52 (53.8%) | 32/52 (61.5%) |
| Within one class among all submitted photos | 28/58 (48.3%) | 32/58 (55.2%) |
| Mean absolute class error among issued readings | 1.73 | 1.52 |

The presentation uses the final offset of −5.37825 degrees fitted after validation on the full cohort. Per-site agreement within one class was 11/11 at Lago di Como, 7/12 at Lake Geneva and 2/11 at Lake Hume. Several other lakes provided only one scored photo. Sampling more independent sites and field comparator readings is needed to estimate transfer to Indian lakes. Observer agreement measures apparent colour, not contamination. To reproduce from `backend`, run `python scripts/fetch_field_colour.py` and `python scripts/evaluate_field_colour.py` with the local EfficientNet suitability checkpoint. Collection also uses requests, Beautiful Soup and Shapely 2. The frozen observation IDs are in `scripts/eyeonwater_cohort.csv`. Per-observation held-out predictions are written to `reports/colour_field_predictions.csv`.

### Floating waste and river vegetation

Use the authors' second release from Banjarmasin. It groups frames by source video and provides a separate test split. The source images and annotations are licensed CC BY 4.0 by Iphan F Radam, yus lena and coauthors. Training resizes images, retains normalized boxes and uses the supplied partition. [Dataset and full author attribution](https://data.mendeley.com/datasets/j26w4m645z/2)

From `backend`, run `python scripts/fetch_river_debris.py` then `python scripts/train_river_debris.py --epochs 12` with the YOLO26n base checkpoint at `yolo26n.pt`. The trainer records the best checkpoint, evaluates it on test images and exports TorchScript for inference. Run `python scripts/calibrate_river_detector.py` to choose the per-class score thresholds on validation images and embed them in the exported checkpoint. Run `python scripts/evaluate_river_detector.py` to measure the served thresholds on the original test images. Training used Ultralytics 8.4.118, torch 2.5.1 and torchvision 0.20.1. The report API returns class, score and normalized bounding box for each displayed detection. These detections do not determine inspection priority.

The 12-epoch model used 1,104 training photos and 315 validation photos. We checked file hashes and named source-video IDs across splits. The 158 test photos contained 649 annotated waste objects and 126 vegetation objects. The following counts use the served model on original files, a minimum box intersection-over-union of 0.50, and one match per reference object.

| Class | Score cutoff | Matched | False detections | Missed | Precision | Recall | AP50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Floating waste | 0.15 | 246 | 403 | 403 | 37.9% | 37.9% | 36.0% |
| River vegetation | 0.20 | 20 | 33 | 106 | 37.7% | 15.9% | 21.5% |

The per-class cutoffs maximize validation F1 on a preselected grid. AP50 summarizes the detector across thresholds on the resized test set. The app labels the boxes as suggestions for human review. An empty result can occur even when objects are visible. Testing on Indian lakes is pending.

**Additional data source**

- The IWHR inland-water debris dataset contains 3,000 annotated images from phones and fixed cameras. It can supplement training for visible surface debris. Assess transfer from the Beijing collection sites to local lakes. [Dataset paper](https://www.nature.com/articles/s41597-025-04594-9)

The separately trained DINOv2 review-priority head uses the local three-class consensus labels.

## How an inspection report moves through the app

The upload accepts an optional timezone-aware `captured_at`. Camera capture records the time in the native app. Browser and gallery submissions can enter the original time or leave it unknown. The server saves photo model outputs and location, matches the nearest catalogued lake within 500 m and creates the report. Fish kills, oil spills, industrial discharge and qualifying photo priority create an operator draft within the upload transaction.

Satellite enrichment runs in the background. For a citizen-reported algal bloom submitted within seven days of capture, the server tests the reported coordinates against the matched lake's approximate mapped polygon. It compares a cloud- and water-masked Sentinel-2 composite for the 14 completed days before the capture date with the same lake's historical 75th percentile. The historical sample uses the capture month and its two adjacent calendar months from prior years. It requires six valid monthly observations and five water pixels per observation. Above-threshold evidence raises inspection priority and creates or updates a single review draft. Unknown dates, weak spatial matches, old photos and missing recent imagery cannot add urgency. Cached monthly and broad point observations provide context. Successful recent queries are reused per lake and UTC capture date within the server process.

Photo priority stays available in `risk_level`. Read `inspection_priority` and `satellite_verdict.evidence.review_reason` on the report endpoint after enrichment. An operator can record a field outcome with `PUT /api/v1/reports/{id}/inspection`, the operator token and a JSON `outcome` of `confirmed`, `no_issue_found` or `inconclusive`. From the backend directory run `python scripts/evaluate_inspection_priority.py --budget 10` to compare the three strategies on conclusively inspected reports. Sample ordinary and deferred reports for field review as well as alerts. Results from only alert-triggered inspections cannot estimate the systemwide missed-incident rate. These routing thresholds are pilot settings.
