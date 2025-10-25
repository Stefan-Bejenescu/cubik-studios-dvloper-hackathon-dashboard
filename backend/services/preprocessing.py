import pandas as pd
import numpy as np
import logging

# Configure logging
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
        logger.info(f"Initial rows: {len(df)}")
        df = df.dropna().drop_duplicates()
        logger.info(f"After cleaning: {len(df)}")

        # Transaction datetime
        df['trans_dt'] = pd.to_datetime(df['trans_date'] + ' ' + df['trans_time'], errors='coerce')
        df = df.sort_values(['acct_num', 'trans_dt']).reset_index(drop=True)

        # Time delta between consecutive transactions
        df['prev_dt'] = df.groupby('acct_num')['trans_dt'].shift(1)
        df['delta_t_sec'] = (df['trans_dt'] - df['prev_dt']).dt.total_seconds().fillna(1e9)

        # Geospatial features
        df['prev_lat'] = df.groupby('acct_num')['lat'].shift(1)
        df['prev_long'] = df.groupby('acct_num')['long'].shift(1)
        df['delta_pos_km'] = haversine_km(df['prev_lat'], df['prev_long'], df['lat'], df['long']).fillna(0).clip(upper=20000)

        home_lat = df.groupby('acct_num')['lat'].transform('median')
        home_long = df.groupby('acct_num')['long'].transform('median')
        df['dist_from_home_km'] = haversine_km(df['lat'], df['long'], home_lat, home_long).fillna(0).clip(upper=20000)

        df['user_to_merchant_km'] = haversine_km(df['lat'], df['long'], df['merch_lat'], df['merch_long']).fillna(0).clip(upper=20000)
        df['roll_user_to_merchant_std_10'] = (
            df.groupby('acct_num')['user_to_merchant_km']
              .transform(lambda s: s.shift(1).rolling(10, min_periods=1).std())
              .fillna(0)
        )

        # Motion metrics
        df['speed_kmh'] = (df['delta_pos_km'] / (df['delta_t_sec'] / 3600)).replace([np.inf, -np.inf], 0).clip(upper=1000)
        df['geo_jump_ratio'] = (df['delta_pos_km'] / (df['delta_t_sec'] / 3600)).replace([np.inf, -np.inf], 0).clip(upper=10000)
        df['geo_jump_flag'] = (df['geo_jump_ratio'] > 500).astype(int)

        # Amount features
        df['prev_amt'] = df.groupby('acct_num')['amt'].shift(1)
        df['delta_amt'] = (df['amt'] - df['prev_amt']).fillna(0)

        for n in [5, 10, 30]:
            grp = df.groupby('acct_num')['amt']
            df[f'roll_amt_mean_{n}'] = grp.transform(lambda s: s.shift(1).rolling(n, min_periods=1).mean())
            df[f'roll_amt_std_{n}'] = grp.transform(lambda s: s.shift(1).rolling(n, min_periods=1).std()).fillna(0)

        df['z_amt_acct'] = (df['amt'] - df['roll_amt_mean_10']) / df['roll_amt_std_10'].replace(0, np.nan)
        df['z_amt_acct'] = df['z_amt_acct'].fillna(0)

        # Novelty detection
        for c in ['merchant', 'category']:
            df[f'{c}_novelty'] = (df.groupby(['acct_num', c]).cumcount() == 0).astype(int)

        # Temporal context
        df['hour'] = df['trans_dt'].dt.hour
        df['dow'] = df['trans_dt'].dt.dayofweek
        df['sin_hour'] = np.sin(2 * np.pi * df['hour'] / 24)
        df['cos_hour'] = np.cos(2 * np.pi * df['hour'] / 24)
        df['is_weekend'] = (df['dow'] >= 5).astype(int)
        df['is_night'] = df['hour'].isin([0, 1, 2, 3, 4, 5]).astype(int)

        # Account tenure and age
        first_dt = df.groupby('acct_num')['trans_dt'].transform('min')
        df['acct_tenure_days'] = (df['trans_dt'] - first_dt).dt.total_seconds() / 86400.0

        df['dob'] = pd.to_datetime(df['dob'], errors='coerce')
        df['age'] = (df['trans_dt'] - df['dob']).dt.days / 365.25
        df['age'] = df['age'].clip(lower=15, upper=100).fillna(df['age'].median())

        # Drop useless columns
        drop_cols = [
            "transaction_id", "ssn", "first", "last", "street",
            "profile", "trans_num", "cc_num",
            "trans_date", "trans_time", "unix_time", "prev_dt", "prev_lat",
            "prev_long", "prev_amt", "hour", "dow", "gender", "city", "zip", "job", "dob",
            "roll_amt_mean_5", "roll_amt_std_5", "roll_amt_mean_30", "roll_amt_std_30"
        ]
        df = df.drop(columns=[c for c in drop_cols if c in df.columns], errors="ignore")

        # Cast categories to string
        for c in ['merchant', 'category', 'state']:
            df[c] = df[c].astype(str)

        logger.info(f"Preprocessing complete. Columns: {len(df.columns)}")
        return df

    except Exception as e:
        logger.exception(f"Error during preprocessing: {e}")
        raise