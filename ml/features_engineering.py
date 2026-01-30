# backend/ml/features_engineering.py
"""
Feature engineering utilities for groundwater recharge model.

Input: DataFrame with columns: ['district', 'date', 'gwl', 'rainfall', 'et']
Output: DataFrame with many derived features (lags, rolling, interactions, cyclical encodings).
"""

import numpy as np
import pandas as pd

def generate_all_features(df_in, fillna_method="ffill"):
    """
    Generate derived features from minimal inputs.
    df_in: DataFrame with columns ['district','date','gwl','rainfall','et']
    Returns DataFrame with derived features for each district.
    """

    df = df_in.copy()
    # Ensure correct dtypes
    df['date'] = pd.to_datetime(df['date'])
    for c in ['gwl','rainfall','et']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
        else:
            df[c] = np.nan

    # Sort
    df = df.sort_values(['district','date']).reset_index(drop=True)

    # We'll compute per-district
    out_frames = []
    for district, g in df.groupby('district', sort=False):
        d = g.sort_values('date').set_index('date').copy()

        # Basic derived
        # effective_recharge
        d['effective_recharge'] = d['rainfall'] - d['et']

        # rolling and lag features for rainfall and effective_recharge
        # Lags: 7,14,30,60,90
        lags = [7,14,30,60,90]
        for lag in lags:
            d[f'rainfall_lag_{lag}d'] = d['rainfall'].shift(lag)
            d[f'effective_recharge_lag_{lag}d'] = d['effective_recharge'].shift(lag)

        # Rolling means / sums
        d['rainfall_7day_ma'] = d['rainfall'].rolling(window=7, min_periods=1).mean()
        d['rainfall_14day_ma'] = d['rainfall'].rolling(window=14, min_periods=1).mean()
        d['rainfall_30day_ma'] = d['rainfall'].rolling(window=30, min_periods=1).mean()
        d['rainfall_60day_ma'] = d['rainfall'].rolling(window=60, min_periods=1).mean()
        d['rainfall_90day_sum'] = d['rainfall'].rolling(window=90, min_periods=1).sum()

        d['et_30day_ma'] = d['et'].rolling(window=30, min_periods=1).mean()

        d['effective_recharge_30day_sum'] = d['effective_recharge'].rolling(window=30, min_periods=1).sum()
        d['effective_recharge_60day_sum'] = d['effective_recharge'].rolling(window=60, min_periods=1).sum()

        # GWL derived
        d['gwl_7day_ma'] = d['gwl'].rolling(window=7, min_periods=1).mean()
        d['gwl_14day_ma'] = d['gwl'].rolling(window=14, min_periods=1).mean()
        d['gwl_change'] = d['gwl'].diff().fillna(0)
        d['gwl_change_7d'] = d['gwl'].diff(7)
        d['gwl_change_30d'] = d['gwl'].diff(30)
        d['gwl_trend_30d'] = d['gwl_change'].rolling(window=30, min_periods=1).sum()

        # Rolling sums of effective recharge already above

        # Ratios and interaction terms
        # avoid div by zero
        d['et_rainfall_ratio'] = d['et'] / (d['rainfall'] + 1e-6)
        d['rainfall_monsoon_interaction'] = d['rainfall'] * 0  # will set after month
        d['gwl_rainfall_interaction'] = d['gwl_change'] * d['rainfall_7day_ma']

        # Date/time features
        d['day_of_year'] = d.index.dayofyear
        d['month'] = d.index.month
        d['year'] = d.index.year

        # Cyclical encodings
        d['month_sin'] = np.sin(2 * np.pi * d['month'] / 12)
        d['month_cos'] = np.cos(2 * np.pi * d['month'] / 12)
        d['day_sin'] = np.sin(2 * np.pi * d['day_of_year'] / 365)
        d['day_cos'] = np.cos(2 * np.pi * d['day_of_year'] / 365)

        # Is monsoon (JJA) - you can adjust months for Indian monsoon if needed
        d['is_monsoon'] = d['month'].isin([6,7,8,9]).astype(int)
        d['rainfall_monsoon_interaction'] = d['rainfall'] * d['is_monsoon']

        # Additional engineered features for redundancy and robustness
        # - moving std-devs
        d['rainfall_7day_std'] = d['rainfall'].rolling(window=7, min_periods=1).std().fillna(0)
        d['gwl_7day_std'] = d['gwl'].rolling(window=7, min_periods=1).std().fillna(0)

        # - ratio features
        d['gwl_to_rainfall_ratio'] = d['gwl'] / (d['rainfall'] + 1e-6)
        d['gwl_to_et_ratio'] = d['gwl'] / (d['et'] + 1e-6)

        # - short-term cumulative rainfall
        d['rainfall_3day_sum'] = d['rainfall'].rolling(window=3, min_periods=1).sum()
        d['rainfall_7day_sum'] = d['rainfall'].rolling(window=7, min_periods=1).sum()
        d['rainfall_30day_sum'] = d['rainfall'].rolling(window=30, min_periods=1).sum()

        # - effective recharge ratios
        d['effective_recharge_to_rainfall'] = d['effective_recharge'] / (d['rainfall'] + 1e-6)

        # - normalize some features by recent mean to capture anomalies
        d['rainfall_div_30day_mean'] = d['rainfall'] / (d['rainfall_30day_ma'] + 1e-6)
        d['effective_recharge_div_30day_mean'] = d['effective_recharge'] / (d['effective_recharge_30day_sum'] / 30.0 + 1e-6)

        # - fill small NaNs (from shifts) with method
        if fillna_method == "ffill":
            d = d.fillna(method='ffill').fillna(method='bfill').fillna(0)
        elif fillna_method == "zero":
            d = d.fillna(0)
        else:
            d = d.fillna(method=fillna_method).fillna(0)

        # attach district column back
        d['district'] = district
        d = d.reset_index().rename(columns={'index':'date'})

        out_frames.append(d)

    out = pd.concat(out_frames, ignore_index=True, sort=False)

    # Re-order columns: date, district, core cols then engineered
    cols = ['district','date','gwl','rainfall','et','effective_recharge',
            'rainfall_7day_ma','rainfall_14day_ma','rainfall_30day_ma','rainfall_60day_ma','rainfall_90day_sum',
            'rainfall_3day_sum','rainfall_7day_sum','rainfall_30day_sum',
            'et_30day_ma',
            'effective_recharge_30day_sum','effective_recharge_60day_sum',
            'rainfall_lag_7d','rainfall_lag_14d','rainfall_lag_30d','rainfall_lag_60d','rainfall_lag_90d',
            'effective_recharge_lag_7d','effective_recharge_lag_14d','effective_recharge_lag_30d','effective_recharge_lag_60d','effective_recharge_lag_90d',
            'gwl_7day_ma','gwl_14day_ma','gwl_change','gwl_change_7d','gwl_change_30d','gwl_trend_30d',
            'month','day_of_year','year','month_sin','month_cos','day_sin','day_cos','is_monsoon',
            'rainfall_monsoon_interaction','et_rainfall_ratio','gwl_rainfall_interaction',
            'rainfall_7day_std','gwl_7day_std','gwl_to_rainfall_ratio','gwl_to_et_ratio',
            'effective_recharge_to_rainfall','rainfall_div_30day_mean','effective_recharge_div_30day_mean'
           ]

    available_cols = [c for c in cols if c in out.columns]
    # keep any other columns too
    remaining = [c for c in out.columns if c not in available_cols]
    final_cols = available_cols + remaining

    return out[final_cols]
