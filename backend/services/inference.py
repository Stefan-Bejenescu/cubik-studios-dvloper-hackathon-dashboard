import pandas as pd
import numpy as np
import joblib
import logging

from services.utils import json_to_dataframe
from services.preprocessing import preprocess_inference

# Setup logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# Load model once at module import
MODEL_PATH = "models/fraud_model_v3.pkl"
THRESHOLD = 0.929

try:
    model = joblib.load(MODEL_PATH)
    logger.info(f"Loaded model from {MODEL_PATH}")
except Exception as e:
    logger.exception(f"Failed to load model: {e}")
    model = None


def run_inference(json_input, threshold: float = THRESHOLD):
    if model is None:
        raise RuntimeError("Model not loaded. Check model path or file integrity.")

    try:
        df_raw = json_to_dataframe(json_input)

        df_proc = preprocess_inference(df_raw)

        df_proc = df_proc.drop(columns=["is_fraud"], errors="ignore")

        probas = model.predict_proba(df_proc)[:, 1]

        preds = (probas >= threshold).astype(int)

        if isinstance(json_input, dict):
            return int(preds[0])
        else:
            return preds.tolist()

    except Exception as e:
        logger.exception(f"Inference failed: {e}")
        raise
