import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)

# Expected schema and dtypes
SCHEMA_DTYPES = {
    "ssn": "string",
    "cc_num": "int64",
    "first": "string",
    "last": "string",
    "gender": "string",
    "street": "string",
    "city": "string",
    "state": "string",
    "zip": "int64",
    "lat": "float64",
    "long": "float64",
    "city_pop": "int64",
    "job": "string",
    "dob": "string",
    "acct_num": "int64",
    "trans_num": "string",
    "trans_date": "string",
    "trans_time": "string",
    "unix_time": "int64",
    "category": "string",
    "amt": "float64",
    "is_fraud": "int64",
    "merchant": "string",
    "merch_lat": "float64",
    "merch_long": "float64",
    "transaction_id": "string"
}

def json_to_dataframe(json_input):
    try:
        # Accept single dict or list of dicts
        if isinstance(json_input, dict):
            records = [json_input]
        elif isinstance(json_input, list):
            records = json_input
        else:
            raise ValueError("Input must be a JSON dict or list of dicts.")

        df = pd.DataFrame(records)

        # Ensure all expected columns exist
        for col, dtype in SCHEMA_DTYPES.items():
            if col not in df.columns:
                df[col] = np.nan
            try:
                df[col] = df[col].astype(dtype)
            except Exception:
                logger.warning(f"Could not cast column {col} to {dtype}, keeping as-is.")

        # Keep only known columns and preserve order
        df = df[list(SCHEMA_DTYPES.keys())]

        logger.info(f"Created DataFrame with shape {df.shape}")
        return df

    except Exception as e:
        logger.exception(f"Error converting JSON to DataFrame: {e}")
        raise
