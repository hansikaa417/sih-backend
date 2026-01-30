Groundwater Monitoring & Prediction — Backend

A complete backend system for **Groundwater Monitoring, Trend Analysis, Recharge Prediction, Alerts, and Data Automation**.  
Built using **Node.js**, **FastAPI (Python ML services)**, and **PostgreSQL**.

---

## Tech Stack

| Component | Technology |
|----------|------------|
| **Main Backend** | Node.js (Express) |
| **ML Services** | Python FastAPI |
| **Database** | PostgreSQL |
| **Automation** | Node Cron Jobs |
| **ML Models** | Scikit-learn, statistical trend models |

---

## Project Structure

```
backend/
│
├── api/                          # Node.js API routes
│   ├── groundwater_map.js
│   ├── groundwater_predict.js
│   └── groundwater_recharge_predict.js
│
├── config/                       # Environment & DB config
│   ├── date.js
│   ├── db.js
│   └── state.js
│
├── cron/                         # Cron-based data fetch scripts
│   ├── evapotrans_cron.js
│   ├── groundwater_cron.js
│   └── rainfall_cron.js
│
├── ml/                           # Python ML microservice
│   ├── alerts/
│   │   └── alert_service.py
│   │
│   ├── models/
│   │   ├── best_model.pkl
│   │   ├── feature_columns_best.pkl
│   │   ├── gw_recharge_alluvial.pkl
│   │   ├── gw_recharge_coastal.pkl
│   │   ├── gw_recharge_hard_rock.pkl
│   │   ├── label_encoder_best.pkl
│   │   └── scaler_best.pkl
│   │
│   ├── trend/
│   │   ├── gw_2018_2024.csv
│   │   ├── sens_slope.py
│   │   ├── trend_router.py
│   │   └── trend_service.py
│   │
│   ├── aquifer_classifier.py
│   ├── classification_features.py
│   ├── classification_model.py
│   ├── db_utils.py
│   ├── features_engineering.py
│   ├── ml_server.py
│   ├── recharge_router.py
│   └── recharge_model.py
│
├── preload/
│   ├── db.py
│   ├── evapotrans_preload.py
│   ├── groundwater_preload.py
│   ├── rainfall_preload.py
│   └── state_list.py
│
├── static/
│   └── trend_images/
│
├── server.js
├── cron-start.js
├── package.json
└── .env
```

---

## Setup Instructions

### 1. Clone the Repository
```bash
git clone <repository-url>
cd backend
```

---

##  Node.js Server Setup

```bash
npm install
node server.js
```

---

## Python ML Server Setup

```bash
cd ml
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn ml_server:app --reload --port 8001
```

---

## Run Cron Jobs

```bash
node cron-start.js
```

---

## API Endpoints

### Node.js
| Endpoint | Description |
|---------|-------------|
| `/api/groundwater-map` | Groundwater map-level data |
| `/api/groundwater-predict` | ML prediction |
| `/api/recharge-predict` | Recharge class prediction |

### FastAPI ML Service
| Endpoint | Description |
|---------|-------------|
| `/trend/analyze` | Trend & Sen’s slope |
| `/recharge/predict` | Recharge prediction |
| `/alerts/generate` | Alerts engine |

---


