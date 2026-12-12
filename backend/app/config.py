import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "tvm_ews")
MODEL_DIR = Path(os.getenv("MODEL_DIR", BASE_DIR / "models"))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
# Use the pre-trained sentence-transformer for log embeddings; falls back to TF-IDF if it can't load.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
USE_TRANSFORMER = os.getenv("USE_TRANSFORMER", "1") == "1"
PREDICTION_HORIZON_DAYS = 7
# Start the real-time live feed when the server starts.
LIVE_AUTOSTART = os.getenv("LIVE_AUTOSTART", "1") == "1"
