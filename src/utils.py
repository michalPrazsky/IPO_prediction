import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import os
import sys
from tqdm import tqdm

def update_missing_one_year_closes(df):
    """
    Updates missing values in 'one_year_close'.
    """
    df = df.copy()

    df['Date_dt'] = pd.to_datetime(df['Date'], errors='coerce').dt.tz_localize(None).dt.normalize()

    cutoff_date = datetime.now() - timedelta(days=366)
    
    mask = (df['one_year_close'].isna()) & (df['Date_dt'] < cutoff_date) & (df['Symbol'].notna())
    target_indices = df[mask].index
    
    if len(target_indices) == 0:
        return df

    print(f"Updating one_year_close for {len(target_indices)} symbols...")

    for idx in tqdm(target_indices):
        symbol = str(df.at[idx, 'Symbol']).strip().upper()
        ipo_date = df.at[idx, 'Date_dt']
        
        try:
            with open(os.devnull, 'w') as f:
                old_stdout, old_stderr = sys.stdout, sys.stderr
                sys.stdout = sys.stderr = f
                try:
                    data = yf.download(symbol, period="max", progress=False, auto_adjust=True)
                finally:
                    sys.stdout, sys.stderr = old_stdout, old_stderr
            
            if data is None or data.empty:
                continue

            if isinstance(data.columns, pd.MultiIndex):
                data.columns = data.columns.get_level_values(0)

            if data.index.tz is not None:
                data.index = data.index.tz_localize(None)
            data.index = data.index.normalize()

            after_ipo = data[data.index >= ipo_date].sort_index()
            
            if not after_ipo.empty:
                start_pos = data.index.get_loc(after_ipo.index[0])
                
                target_pos = start_pos + 252
                
                if len(data) > target_pos:
                    close_price = data.iloc[target_pos]['Close']
                else:
                    close_price = data.iloc[-1]['Close']
                
                df.at[idx, 'one_year_close'] = round(float(close_price), 3)
                
        except Exception:
            continue

    df.drop(columns=['Date_dt'], inplace=True)
    return df