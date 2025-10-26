import os
import joblib
import threading

_model = None
_model_lock = threading.Lock()


def get_model(model_path: str = "models/fraud_model_v3.pkl"):
    """
    Loads and returns the pickled model once.
    Subsequent calls reuse the cached model (thread-safe).
    """
    global _model

    if _model is None:
        with _model_lock:
            if _model is None:  # double-checked locking
                if not os.path.exists(model_path):
                    raise FileNotFoundError(f"Model file not found: {model_path}")
                
                print(f"[MODEL] Loading pickled model from {model_path} ...")
                _model = joblib.load(model_path)
                print("[MODEL] Model successfully loaded and cached.")
    return _model
