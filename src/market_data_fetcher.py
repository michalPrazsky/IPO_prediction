import pandas as pd
import yfinance as yf
import logging
import os
from datetime import timedelta
from tqdm import tqdm

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class MarketDataFetcher:
    """
    Encapsulates logic for downloading IPO data from Yahoo Finance
    """
    def __init__(self, input_file, output_file):
        self.input_file = input_file
        self.output_file = output_file
        self.ipo_df = None 

    def _fetch_row_data(self, row, results_list):
        """Helper method for downloading data for one row."""
        ticker_symbol = row['Symbol']
        ipo_date = row['Date']

        if pd.isna(ipo_date):
            logging.warning(f"Skipping {ticker_symbol}, no valid IPO date.")
            results_list.append({'Symbol': ticker_symbol})
            return

        start_date_1d = ipo_date
        end_date_1d = ipo_date + timedelta(days=7) 
        start_date_1y = ipo_date + timedelta(days=365)
        end_date_1y = start_date_1y + timedelta(days=7)

        data_row = {'Symbol': ticker_symbol}
        try:
            stock = yf.Ticker(ticker_symbol)

            first_day_data = stock.history(start=start_date_1d, end=end_date_1d, auto_adjust=True)
            if not first_day_data.empty:
                first_trading_day = first_day_data.iloc[0]
                data_row['first_day_close'] = first_trading_day['Close']
                data_row['first_day_high'] = first_trading_day['High']
                data_row['first_day_volume'] = first_trading_day['Volume']
            
            one_year_data = stock.history(start=start_date_1y, end=end_date_1y, auto_adjust=True)
            if not one_year_data.empty:
                data_row['one_year_close'] = one_year_data.iloc[0]['Close']
            
        except Exception as e:
            logging.warning(f"Error downloading data for ticker - {ticker_symbol}: {e}")

        results_list.append(data_row)

    def run(self):
        """
        Main method that manages the whole process.
        """
        if not os.path.exists(self.input_file):
            logging.critical(f"Input file {self.input_file} not found! Exiting...")
            return

        logging.info(f"Loading data from file {self.input_file}...")
        self.ipo_df = pd.read_csv(self.input_file)
        self.ipo_df['Date'] = pd.to_datetime(self.ipo_df['Date'], errors='coerce')

        results = []
        for _, row in tqdm(self.ipo_df.iterrows(), total=self.ipo_df.shape[0], desc="Downloading market data"):
            self._fetch_row_data(row, results)

        enriched_df = pd.DataFrame(results)
        final_df = self.ipo_df.merge(enriched_df, on='Symbol', how='left')
        
        final_df.to_csv(self.output_file, index=False)
        logging.info(f"Final dataset saved to {self.output_file}")