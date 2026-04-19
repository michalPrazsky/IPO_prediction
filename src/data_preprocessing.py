import pandas as pd
import numpy as np
import re
import logging

def clean_financial_value(value):
    """Converts text financial values to float."""
    if pd.isna(value) or value in ['N/A', '<NA>', '--', '']:
        return 0.0
    
    val_str = str(value).strip()
    try:
        is_negative = False
        if val_str.startswith('(') and val_str.endswith(')'):
            is_negative = True
            val_str = val_str[1:-1]
            
        val_str = val_str.replace('$', '').replace(',', '')
        
        if '-' in val_str and not val_str.startswith('-'):
            parts = val_str.split('-')
            return (float(parts[0]) + float(parts[1])) / 2.0
            
        result = float(val_str)
        return -result if is_negative else result
    except:
        return np.nan

def is_spac(df):
    """Returns mask (True/False) for companies, looking like SPACs."""

    pattern = r'\bAcquisition\b|\bMerger\b|\bSPAC\b|\bBlank Check\b'
    name_match = df['Company Name'].str.contains(pattern, case=False, na=False)
    
    ticker_match = df['Symbol'].str.endswith('U', na=False)

    price_10 = (df['IPO_Price_numeric'] >= 9.9) & (df['IPO_Price_numeric'] <= 10.1)
    no_revenue = df['Revenue_numeric'].fillna(0).abs() < 100000
    is_shell = price_10 & no_revenue
    
    return name_match | ticker_match | is_shell

def fix_splits(df):
    """
    Optimization of splits not recorded from data
    """
    df = df.copy()

    df['raw_split_factor'] = df['first_day_close'] / df['IPO_Price_numeric']

    split_mask = (df['raw_split_factor'] > 3.0) | (df['raw_split_factor'] < 0.33)
    
    def normalize_factor(f):
        if f > 1:
            return round(f) 
        else:
            return 1 / round(1/f) 

    df.loc[split_mask, 'final_factor'] = df.loc[split_mask, 'raw_split_factor'].apply(normalize_factor)
    df['final_factor'] = df['final_factor'].fillna(1.0)

    price_cols = ['first_day_close', 'first_day_high', 'one_year_close']
    for col in price_cols:
        if col in df.columns:
            df[col] = df[col] / df['final_factor']

    if 'first_day_volume' in df.columns:
        df['first_day_volume'] = df['first_day_volume'] * df['final_factor']
        
    logging.info(f"Fixed potential splits for {split_mask.sum()} companies.")
    
    return df.drop(columns=['raw_split_factor', 'final_factor'])

def calculate_ratios(df):
    """
    Calculation of financial ratios for ML features.
    """
    df = df.copy()
    
    df['is_pre_revenue'] = (df['Revenue_numeric'] == 0).astype(int)
    
    df['first_day_return'] = (df['first_day_close'] - df['IPO_Price_numeric']) / df['IPO_Price_numeric']
    df['first_day_high_return'] = (df['first_day_high'] - df['IPO_Price_numeric']) / df['IPO_Price_numeric']
    
    df['close_vs_high_pct'] = (df['first_day_high'] - df['first_day_close']) / df['first_day_high'].replace(0, np.nan)
    df['close_vs_high_pct'] = df['close_vs_high_pct'].fillna(0)
    
    df['first_day_volume_ratio'] = df['first_day_volume'] / df['Shares_numeric'].replace(0, np.nan)
    df['first_day_volume_ratio'] = df['first_day_volume_ratio'].fillna(0)

    df['market_cap'] = df['Shares_numeric'] * df['IPO_Price_numeric']

    df['net_profit_margin'] = df['Net Income_numeric'] / df['Revenue_numeric']
    df['net_profit_margin'] = df['net_profit_margin'].replace([np.inf, -np.inf], -15)
    df['net_profit_margin'] = df['net_profit_margin'].fillna(-15)
    
    mask_margin = df['net_profit_margin'] != -15
    df.loc[mask_margin, 'net_profit_margin'] = df.loc[mask_margin, 'net_profit_margin'].clip(lower=-10, upper=2.0)

    df['debt_to_equity_ratio'] = df['Total Liabilities_numeric'] / df["Stockholders' Equity_numeric"]
    df['debt_to_equity_ratio'] = df['debt_to_equity_ratio'].replace([np.inf, -np.inf], 100)
    df['debt_to_equity_ratio'] = df['debt_to_equity_ratio'].fillna(100)
    
    mask_debt = df['debt_to_equity_ratio'] != 100
    df.loc[mask_debt, 'debt_to_equity_ratio'] = df.loc[mask_debt, 'debt_to_equity_ratio'].clip(lower=-10, upper=99)

    return df

def add_macro_and_target(df, macro_df):
    """Merges macro context and calculates the NASDAQ target variable."""
    df = df.copy()
    macro = macro_df.copy()
    
    df['Date'] = pd.to_datetime(df['Date']).dt.tz_localize(None)
    macro['Date'] = pd.to_datetime(macro['Date']).dt.tz_localize(None)
    
    df = pd.merge_asof(df.sort_values('Date'), macro.sort_values('Date'), on='Date')
    
    def get_6m_perf(row):
        target_date = row['Date'] - pd.Timedelta(days=180)
        past_macro = macro[macro['Date'] <= target_date]
        if not past_macro.empty:
            return (row['nasdaq_close'] - past_macro.iloc[-1]['nasdaq_close']) / past_macro.iloc[-1]['nasdaq_close']
        return np.nan

    df['nasdaq_perf_6m'] = df.apply(get_6m_perf, axis=1)

    def get_target(row):
        if pd.isna(row['one_year_close']): return np.nan
        ipo_ret = (row['one_year_close'] - row['IPO_Price_numeric']) / row['IPO_Price_numeric']
        
        target_date = row['Date'] + pd.Timedelta(days=365)
        future_macro = macro[macro['Date'] >= target_date]
        if not future_macro.empty:
            nasdaq_ret = (future_macro.iloc[0]['nasdaq_close'] - row['nasdaq_close']) / row['nasdaq_close']
            return 1 if ipo_ret > nasdaq_ret else 0
        return np.nan

    df['target_beat_nasdaq'] = df.apply(get_target, axis=1)
    return df