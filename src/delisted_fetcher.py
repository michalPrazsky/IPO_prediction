import pandas as pd
import yfinance as yf
import time
import os
import warnings
from tqdm import tqdm

class DelistedFetcher:
    """
    Encapsulates logic for downloading data for delisted IPOs.
    """
    def __init__(self, input_file, output_file):
        self.input_file = input_file
        self.output_file = output_file
        self.df = None

    def _load_data(self):
        """
        Loading data for delisted fetcher.
        """
        if os.path.exists(self.output_file):
            self.df = pd.read_csv(self.output_file)
        else:
            self.df = pd.read_csv(self.input_file)
            
        self.df['Date'] = pd.to_datetime(self.df['Date'], errors='coerce').dt.tz_localize(None).dt.normalize()
        self.df['Symbol'] = self.df['Symbol'].astype(str).str.strip().str.upper()
        
        schema = {
            'first_day_close': 'float64',
            'first_day_high': 'float64',
            'first_day_volume': 'float64',
            'one_year_close': 'float64',
            'found_via': 'object'
        }
        
        for col, dtype in schema.items():
            if col not in self.df.columns:
                self.df[col] = None
            self.df[col] = self.df[col].astype(dtype)

    def run(self):
        """
        Main method that manages the whole process.
        """
        self._load_data()
        
        mask = self.df['first_day_close'].isna()
        missing_indices = self.df[mask].index
        
        if len(missing_indices) == 0:
            return

        for idx in tqdm(missing_indices, desc="Rescuing data"):
            ticker = str(self.df.at[idx, 'Symbol'])
            ipo_date = self.df.at[idx, 'Date']
            
            if pd.isna(ipo_date) or ticker == 'NAN': 
                continue

            for v in [ticker, f"{ticker}Q", f"{ticker}.PK"]:
                try:
                    data = yf.download(v, period="max", progress=False, auto_adjust=True)
                    
                    if data is None or data.empty:
                        continue
                    
                    if isinstance(data.columns, pd.MultiIndex):
                        data.columns = data.columns.get_level_values(0)
                    
                    data.index = data.index.tz_localize(None).normalize()
                    after_ipo = data[data.index >= ipo_date].sort_index()
                    
                    if not after_ipo.empty:
                        res = after_ipo.iloc[0]
                        self.df.at[idx, 'first_day_close'] = round(float(res['Close']), 2)
                        self.df.at[idx, 'first_day_high'] = round(float(res['High']), 2)
                        self.df.at[idx, 'first_day_volume'] = int(res['Volume'])
                        self.df.at[idx, 'found_via'] = str(v)
                        
                        pos = data.index.get_loc(after_ipo.index[0]) + 252
                        if len(data) > pos:
                            val = data.iloc[pos]['Close']
                        else:
                            val = data.iloc[-1]['Close']
                            
                        self.df.at[idx, 'one_year_close'] = round(float(val), 2)
                        
                        self.df.to_csv(self.output_file, index=False)
                        break 
                except:
                    continue
            
            time.sleep(0.6)