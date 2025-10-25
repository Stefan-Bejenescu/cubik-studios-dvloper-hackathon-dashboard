import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def haversine_km(lat1, lon1, lat2, lon2):
    EARTH_R = 6371.0088
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))

def preprocess(df: pd.DataFrame) -> pd.DataFrame:
    try:
        df = df.dropna(subset=['trans_date', 'trans_time', 'lat', 'long', 'merch_lat', 'merch_long'])
        df['trans_dt'] = pd.to_datetime(
            df['trans_date'].astype(str) + ' ' + df['trans_time'].astype(str),
            errors='coerce'
        )

        df['user_to_merchant_km'] = haversine_km(df['lat'], df['long'], df['merch_lat'], df['merch_long']).clip(upper=20000)
        home_lat = df.groupby('acct_num')['lat'].transform('median')
        home_long = df.groupby('acct_num')['long'].transform('median')
        df['dist_from_home_km'] = haversine_km(df['lat'], df['long'], home_lat, home_long).clip(upper=20000)

        df['hour'] = df['trans_dt'].dt.hour.fillna(0).astype(int)
        df['dow'] = df['trans_dt'].dt.dayofweek.fillna(0).astype(int)
        df['sin_hour'] = np.sin(2 * np.pi * df['hour'] / 24)
        df['cos_hour'] = np.cos(2 * np.pi * df['hour'] / 24)
        df['is_weekend'] = (df['dow'] >= 5).astype(int)
        df['is_night'] = df['hour'].isin([0,1,2,3,4,5]).astype(int)

        df['dob'] = pd.to_datetime(df['dob'], errors='coerce')
        df['age'] = ((df['trans_dt'] - df['dob']).dt.days / 365.25).clip(lower=15, upper=100)
        df['age'] = df['age'].fillna(df['age'].median())

        drop_cols = [
            "transaction_id", "ssn", "first", "last", "street",
            "trans_date", "trans_time", "unix_time", "gender", "city",
            "zip", "job", "dob", "cc_num", "trans_num"
        ]
        df = df.drop(columns=[c for c in drop_cols if c in df.columns], errors="ignore")

        for c in ['merchant', 'category', 'state']:
            if c in df.columns:
                df[c] = df[c].astype(str)

        logger.info(f"Preprocessing complete — {len(df.columns)} features, {len(df):,} rows.")
        return df

    except Exception as e:
        logger.exception(f"Error during preprocessing: {e}")
        raise