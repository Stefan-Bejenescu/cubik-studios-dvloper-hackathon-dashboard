import pandas as pd
import numpy as np
import joblib
import logging

from services.utils import json_to_dataframe
from services.preprocessing import preprocess

# Setup logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Load model once at module import
MODEL_PATH = "models/fraud_model.pkl"
THRESHOLD = 0.76

try:
    model = joblib.load(MODEL_PATH)
    logger.info(f"✅ Loaded model from {MODEL_PATH}")
except Exception as e:
    logger.exception(f"❌ Failed to load model: {e}")
    model = None


def run_inference(json_input, threshold: float = THRESHOLD):
    if model is None:
        raise RuntimeError("Model not loaded. Check model path or file integrity.")

    try:
        # 1️⃣ Convert JSON → DataFrame
        df_raw = json_to_dataframe(json_input)

        # 2️⃣ Apply preprocessing
        df_proc = preprocess(df_raw)

        # Drop ground truth column if present
        df_proc = df_proc.drop(columns=["is_fraud"], errors="ignore")

        # 3️⃣ Predict fraud probabilities
        probas = model.predict_proba(df_proc)[:, 1]

        # 4️⃣ Apply custom threshold
        preds = (probas >= threshold).astype(int)

        # 4️⃣ Return scalar for single input, list for multiple
        if isinstance(json_input, dict):
            return int(preds[0])
        else:
            return preds.tolist()

    except Exception as e:
        logger.exception(f"❌ Inference failed: {e}")
        raise
