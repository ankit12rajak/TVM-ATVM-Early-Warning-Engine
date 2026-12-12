# TVM / ATVM Log & Error-Code Early Warning NLP Engine

Predicts ticket-machine breakdowns days in advance from their logs and error codes,
shows every machine's health on a map of India (pick a state or UT at the top), and turns
warnings into maintenance work orders.

```
machine logs ─► ingest ─► NLP (Drain3 templates + MiniLM classifier) ─► features
            ─► LightGBM 7-day failure risk + Isolation Forest/DeepLog anomaly + Weibull life
            ─► health score ─► alerts ─► work orders ─► technician feedback ─► retraining
```

## Stack
| Layer | Tech |
|---|---|
| Frontend | React 19 (Vite), react-leaflet + OpenStreetMap, Recharts |
| Backend | Python 3.13, FastAPI, WebSocket |
| Database | MongoDB 8 (`tvm_ews`) |
| NLP | Drain3 (templates), sentence-transformers `all-MiniLM-L6-v2` + logistic regression |
| Prediction | LightGBM (failure in 7 days), SHAP reasons, Isolation Forest + DeepLog LSTM (anomaly), lifelines Weibull (remaining life) |

## First-time setup
Requires Python 3.11+, Node 20+, MongoDB running on `localhost:27017`.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python -m scripts.seed        # 120 days of simulated history, 290 machines in all states (~70 s)
.venv\Scripts\python -m scripts.build_nlp   # templates + NLP classifier (~70 s, downloads MiniLM once)
.venv\Scripts\python -m scripts.train       # prediction models + health scores + alerts (~70 s)
cd ..\frontend
npm install
```

## Run
```powershell
cd backend; .venv\Scripts\python -m uvicorn app.main:app --port 8000
```
```powershell
cd frontend; npm run dev
```
Open http://localhost:5173 and choose a state in the drop-down at the top.
The live feed starts with the server and runs on the real clock: new log lines every 5 s,
fresh health scores every 30 s, and any gap since the server last ran is filled in first
(set `LIVE_AUTOSTART=0` to start it paused; **Pause / Go live** in the header toggles it).

## Tests
```powershell
cd backend; .venv\Scripts\python -m pytest tests -q
```
Tests use a separate `tvm_ews_test` database and a temporary model folder.

## Using real machine data
The simulator stands in for real machines because no public TVM/ATVM log dataset exists.
To switch to real data:
1. **Machines**: load the machine register into the `machines` collection (`_id`, `kind`, `station_name`, `line`, `state` (e.g. `WB`), `location` GeoJSON point, `install_date`, `footfall`). State codes and names are in `engine/stations.py`.
2. **Error codes**: replace `backend/engine/catalog.py` with the vendor code list (code → component, severity, action, spare).
3. **Logs**: POST lines to `/api/ingest/lines` or upload a file to `/api/ingest/file`.
   Format: `2026-12-01T10:02:11Z ATVM-DDR-01 WARN [HOP-201] message` (the `[CODE]` is optional;
   adapt `engine/logformat.py` if your format differs).
4. **Transactions** (optional but useful): POST hourly totals to `/api/ingest/transactions`.
5. **Maintenance history**: insert past repairs into `maintenance` (`type: corrective`, `component`, `closed_ts`) - these are the failure labels.
6. Run `scripts.build_nlp` and `scripts.train`, then retrain regularly (AI models page → Retrain now).

## Main API
| Endpoint | Purpose |
|---|---|
| `GET /api/states` | Every state / UT with machine count and map area |
| `GET /api/machines?state=WB`, `/api/machines/{id}` | Machines with current health (most list endpoints take `state=`) |
| `GET /api/fleet/summary`, `/api/fleet/history` | Fleet KPIs, health sparklines |
| `GET /api/logs`, `/api/nlp/search?q=` | Log query, semantic search |
| `POST /api/ingest/lines`, `/api/ingest/file` | Log ingest (parsed + NLP-tagged on arrival) |
| `GET /api/alerts`, `PATCH /api/alerts/{id}` | Early-warning alerts |
| `GET/POST /api/tickets`, `PATCH /api/tickets/{id}` | Work orders and technician feedback |
| `POST /api/models/retrain`, `GET /api/models/metrics` | Retrain, model quality |
| `POST /api/live` | Pause / resume the real-time live feed |
| `WS /ws` | Live updates to the UI |

## Notes
- Map tiles come from the public OpenStreetMap server, which is fine for development. For production use a tile provider or your own tile server.
- Station coordinates in `engine/stations.py` are approximate. Sikkim, Ladakh, Lakshadweep, Andaman and Nicobar, and Dadra and Nagar Haveli and Daman and Diu have no railway stations, so they show no machines.
