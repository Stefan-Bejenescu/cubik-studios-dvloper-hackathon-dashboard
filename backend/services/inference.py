import pandas as pd
import numpy as np
import joblib
import logging
from catboost import Pool

from services.utils import json_to_dataframe
from services.preprocessing import preprocess_inference

# Setup logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# --- Constants ---
MODEL_PATH = "models/fraud_model_v3.pkl"
THRESHOLD = 0.929

# --- Load model once at module import ---
try:
    model = joblib.load(MODEL_PATH)
    logger.info(f"Loaded model from {MODEL_PATH}")
except Exception as e:
    logger.exception(f"Failed to load model: {e}")
    model = None


def run_inference(json_input, threshold: float = THRESHOLD):
    """
    Runs fraud prediction inference using a pre-trained CatBoost model.
    """
    if model is None:
        raise RuntimeError("Model not loaded. Check model path or file integrity.")

    try:
        # --- 1. Parse JSON into DataFrame ---
        df_raw = json_to_dataframe(json_input)

        # --- 2. Preprocess features ---
        df_proc = preprocess_inference(df_raw)
        df_proc = df_proc.drop(columns=["is_fraud"], errors="ignore")

        # --- 3. Define categorical columns (must match training setup) ---
        categorical_cols = [
            "gender", "city", "state", "job", "category", "merchant"
        ]

        # --- 4. Enforce dtype for categorical columns ---
        for col in categorical_cols:
            if col in df_proc.columns:
                df_proc[col] = df_proc[col].fillna("Unknown").astype("string")

        # --- 5. Align column order with model training (optional but safe) ---
        if hasattr(model, "feature_names_"):
            train_cols = model.feature_names_
            missing = [c for c in train_cols if c not in df_proc.columns]
            if missing:
                logger.warning(f"Missing columns in inference data: {missing}")
            df_proc = df_proc[[c for c in train_cols if c in df_proc.columns]]

        # --- 6. Create CatBoost Pool with categorical feature indices ---
        pool = Pool(df_proc, cat_features=categorical_cols)

        # --- 7. Predict probabilities and apply threshold ---
        probas = model.predict_proba(pool)[:, 1]
        preds = (probas >= threshold).astype(int)

        # --- 8. Return consistent output format ---
        if isinstance(json_input, dict):
            return int(preds[0])
        else:
            return preds.tolist()

    except Exception as e:
        logger.exception(f"Inference failed: {e}")
        raise