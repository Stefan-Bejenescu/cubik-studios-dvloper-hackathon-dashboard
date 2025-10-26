import pandas as pd
import numpy as np
import logging
from sklearn.cluster import KMeans

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def haversine_km(lat1, lon1, lat2, lon2):
    EARTH_R = 6371.0088
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))

def preprocess_inference(df: pd.DataFrame) -> pd.DataFrame:
    df["trans_dt"] = pd.to_datetime(
        df["trans_date"].astype(str) + " " + df["trans_time"].astype(str)
    )

    # --- Base time components ---
    df["hour"] = df["trans_dt"].dt.hour
    df["weekday"] = df["trans_dt"].dt.weekday
    df["day"] = df["trans_dt"].dt.day
    df["month"] = df["trans_dt"].dt.month

    df["is_weekend"] = df["weekday"].isin([5, 6]).astype(int)
    df["is_night"] = df["hour"].between(0, 6).astype(int)

    df["seconds_since_midnight"] = (
        df["trans_dt"].dt.hour * 3600 +
        df["trans_dt"].dt.minute * 60 +
        df["trans_dt"].dt.second
    )

    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["weekday_sin"] = np.sin(2 * np.pi * df["weekday"] / 7)
    df["weekday_cos"] = np.cos(2 * np.pi * df["weekday"] / 7)

    df["unix_time_norm"] = (
        (df["unix_time"] - df["unix_time"].min()) /
        (df["unix_time"].max() - df["unix_time"].min())
    )

    df = df.drop(columns=["trans_date", "trans_time"], errors="ignore")

    # --- Base deltas ---
    df["geo_delta_lat"] = df["merch_lat"] - df["lat"]
    df["geo_delta_long"] = df["merch_long"] - df["long"]

    # --- Haversine distance (km) ---
    R = 6371.0088
    lat1, lon1, lat2, lon2 = map(np.radians, [df["lat"], df["long"], df["merch_lat"], df["merch_long"]])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = np.sin(dlat/2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon/2)**2
    df["distance_km"] = 2 * R * np.arcsin(np.sqrt(a))

    # --- Area density proxy ---
    df["area_density"] = df["city_pop"] / (np.pi * (df["distance_km"] + 1e-6)**2)

    # --- Directional bias (angle in radians) ---
    df["user_merchant_angle"] = np.arctan2(df["geo_delta_lat"], df["geo_delta_long"])

    # --- Log-transform: dampens large-value outliers ---
    df["log_amt"] = np.log1p(df["amt"])

    # --- Ratio of amount to city population (size contextualization) ---
    df["amt_to_citypop_ratio"] = df["amt"] / (df["city_pop"] + 1e-6)

    # --- Optional: sequential features if ordered by time ---
    if "unix_time" in df.columns:
        df = df.sort_values("unix_time").reset_index(drop=True)
        df["amt_diff_to_prev"] = df["amt"].diff().fillna(0)
        df["amt_growth_rate"] = (df["amt"] - df["amt"].shift(1)) / (df["amt"].shift(1) + 1e-6)
    else:
        df["amt_diff_to_prev"] = 0.0
        df["amt_growth_rate"] = 0.0

    # --- Normalized by geo distance (if available) ---
    if "distance_km" in df.columns:
        df["amt_per_distance"] = df["amt"] / (df["distance_km"] + 1e-3)
    else:
        df["amt_per_distance"] = 0.0

    # --- Binary: remote area (below 25th percentile of current batch) ---
    q1 = df["city_pop"].quantile(0.25)
    df["is_remote_area"] = (df["city_pop"] < q1).astype(int)

    # --- Log-scale population normalization ---
    df["log_city_pop"] = np.log1p(df["city_pop"])

    # --- Joint influence of city size & category risk ---
    if "category_fraud_rate" in df.columns:
        df["pop_category_interaction"] = df["city_pop"] * df["category_fraud_rate"]
    else:
        df["pop_category_interaction"] = 0.0  # safe fallback if unavailable

    # --- Ratio of distance to population (travel vs density) ---
    if "distance_km" in df.columns:
        df["pop_distance_ratio"] = df["distance_km"] / (df["city_pop"] + 1e-6)
    else:
        df["pop_distance_ratio"] = 0.0
    
    # --- Long-distance night-time purchases ---
    if {"distance_km", "is_night"}.issubset(df.columns):
        df["geo_time_interaction"] = df["distance_km"] * df["is_night"]
    else:
        df["geo_time_interaction"] = 0.0

    # --- Unusual weekend spending patterns ---
    if {"z_amt_category", "is_weekend"}.issubset(df.columns):
        df["amt_time_interaction"] = df["z_amt_category"] * df["is_weekend"]
    else:
        df["amt_time_interaction"] = 0.0

    # --- Far purchases in low-density areas ---
    if {"distance_km", "city_pop"}.issubset(df.columns):
        df["geo_pop_interaction"] = df["distance_km"] / (df["city_pop"] + 1e-6)
    else:
        df["geo_pop_interaction"] = 0.0

    # --- Temporal bias per category ---
    if {"category_fraud_rate", "is_night"}.issubset(df.columns):
        df["category_temporal_interaction"] = df["category_fraud_rate"] * df["is_night"]
    else:
        df["category_temporal_interaction"] = 0.0

    # --- High-risk merchant with abnormal spend ---
    if {"merchant_fraud_rate", "z_amt_category"}.issubset(df.columns):
        df["merchant_amount_pattern"] = df["merchant_fraud_rate"] * df["z_amt_category"]
    else:
        df["merchant_amount_pattern"] = 0.0

    drop_id_cols = [
        "transaction_id", "ssn", "first", "last", "street",
        "profile", "trans_num", "cc_num"
    ]

    drop_redundant_cols = [
        "trans_date", "trans_time", "unix_time",   # merged into trans_dt
        "prev_dt", "prev_lat", "prev_long", "prev_amt",  # lag scaffolding
        "hour", "dow",                             # replaced by sin/cos, weekend/night flags
        "merchant_cum_sum", "merchant_cum_count",  # used for risk calc
        "cat_cum_sum", "cat_cum_count",            # used for category_risk
    ]

    drop_extra_rolls = [
        "roll_amt_mean_5", "roll_amt_std_5",
        "roll_amt_mean_30", "roll_amt_std_30",
    ]

    drop_leaky_cols = ["merchant_risk"]

    drop_cols = (
        drop_id_cols +
        drop_redundant_cols +
        drop_extra_rolls +
        drop_leaky_cols
    )

    df = df.drop(columns=[c for c in drop_cols if c in df.columns], errors="ignore")
    print(f"Columns after pruning: {len(df.columns)}")

    drop_more = [
        "zip",                   # too granular / not generalizable
        "trans_dt",              # replaced by sin/cos & flags
        "delta_pos_km",          # redundant with user_to_merchant_km
        "dist_from_home_km",     # same story
        "roll_amt_mean_10"       # correlated with std
    ]

    df = df.drop(columns=[c for c in drop_more if c in df.columns], errors="ignore")

    essential_features = [
        # --- categorical ---
        "gender", "city", "state", "job", "category", "merchant",

        # --- geospatial ---
        "lat", "long", "merch_lat", "merch_long", "city_pop",

        # --- transaction core ---
        "amt", "delta_amt", "z_amt_acct",

        # --- spatial deltas ---
        "user_to_merchant_km", "roll_user_to_merchant_std_10",

        # --- novelty / rarity ---
        "merchant_novelty", "category_novelty",

        # --- temporal ---
        "sin_hour", "cos_hour", "is_weekend", "is_night",

        # --- demographic ---
        "age",

        # --- variability ---
        "roll_amt_std_10",

        # --- target ---
        "is_fraud",
    ]

    # Keep only those columns that exist in df
    df = df[[col for col in essential_features if col in df.columns]].copy()

    # Ensure categorical dtypes are strings
    categoricals = ["gender", "city", "state", "job", "category", "merchant"]
    for col in categoricals:
        if col in df.columns:
            df[col] = df[col].astype(str)

    return df