import pandas as pd
import yfinance as yf
from pandas_datareader import data as pdr
import logging
from datetime import timedelta
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class MacroDataFetcher:
    """
    Encapsulates logic for downloading macro data
    """
    def __init__(self, start_date, end_date):
        self.start_date = start_date
        self.end_date = end_date
        self.fred_start_date = (pd.to_datetime(self.start_date) - timedelta(days=90)).strftime('%Y-%m-%d')
        
    def _get_robust_session(self):
        """Initialize HTTP session with automatic retries."""
        session = requests.Session()

        retries = Retry(
            total=5, 
            backoff_factor=1, 
            status_forcelist=[429, 500, 502, 503, 504]
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount('https://', adapter)
        session.mount('http://', adapter)
        return session

    def fetch_and_save_data(self, output_file):
        logging.info(f"Downloading macro data from {self.start_date} to {self.end_date}...")
        
        try:
            logging.info("Downloading VIX and NASDAQ from yfinance...")
            daily_data = yf.download(['^VIX', '^IXIC'], start=self.start_date, end=self.end_date, auto_adjust=True)
            
            if daily_data.empty:
                logging.error("Could not download data from yfinance.")
                return False
                
            daily_data_close = daily_data['Close'].rename(columns={'^VIX': 'vix_close', '^IXIC': 'nasdaq_close'})

            logging.info("Downloading FEDFUNDS and CPIAUCNS from FRED...")
            fred_symbols = ['FEDFUNDS', 'CPIAUCNS']
            
            robust_session = self._get_robust_session()
            
            monthly_data = pdr.get_data_fred(
                fred_symbols, 
                self.fred_start_date, 
                self.end_date, 
                session=robust_session
            )
            
            logging.info("Processing and merging data...")
            monthly_data_lagged = monthly_data.shift(1)
            daily_fred_data = monthly_data_lagged.resample('D').ffill()
            daily_fred_data.rename(columns={'FEDFUNDS': 'interest_rate', 'CPIAUCNS': 'cpi_inflation'}, inplace=True)

            final_df = daily_data_close.join(daily_fred_data, how='left')
            final_df.ffill(inplace=True)
            final_df = final_df.loc[self.start_date:]
            final_df.dropna(inplace=True)

            final_df.index.name = 'Date'
            final_df.to_csv(output_file)
            logging.info(f"Macro data saved to {output_file}.")
            return True

        except Exception as e:
            logging.error(f"Error downloading data: {e}", exc_info=True)
            return False