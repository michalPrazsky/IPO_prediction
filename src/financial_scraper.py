import pandas as pd
import time
import logging
import os
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

class FinancialScraper:
    """
    Encapsulates logic for downloading financial data to existing list of IPOs.
    """
    def __init__(self, input_file, output_file):
        self.input_file = input_file
        self.output_file = output_file
        self.driver = self._setup_driver()

    def _setup_driver(self):
        """Set up and returns instance of Chrome WebDriver."""
        logging.info("Setting up Chrome WebDriver...")
        options = webdriver.ChromeOptions()
        options.add_argument("--headless")
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        logging.info("WebDriver set up.")
        return driver

    def __enter__(self):
        """Method for 'with' block - returns itself."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Method for 'with' block - closes WebDriver on exit."""
        logging.info("Closing WebDriver.")
        if self.driver:
            self.driver.quit()

    def _get_financial_data(self, deal_id):
        """Downloads financial data for one Deal ID."""
        if not deal_id or pd.isna(deal_id): 
            logging.warning("Missing Deal ID, could not download data.")
            return {}

        financials_url = f"https://www.nasdaq.com/market-activity/ipos/financial-filings?dealId={deal_id}"
        self.driver.get(financials_url)

        financials_data = {}
        try:
            container = WebDriverWait(self.driver, 15).until(
                EC.visibility_of_element_located((By.CLASS_NAME, "insert-data-financials"))
            )
            rows = container.find_elements(By.TAG_NAME, 'tr')
            for row in rows:
                try:
                    header = row.find_element(By.TAG_NAME, 'th').text.strip()
                    value = row.find_element(By.TAG_NAME, 'td').text.strip()
                    financials_data[header] = value
                except NoSuchElementException:
                    continue
            logging.info(f"Successfully downloaded data for Deal ID: {deal_id}")
            time.sleep(1) 
            return financials_data
        except TimeoutException:
            logging.warning(f"Data for Deal ID {deal_id} not found (timeout).")
            return {}
        except Exception as e:
            logging.error(f"Unexpected error downloading data for Deal ID {deal_id}: {e}")
            return {}

    def run(self):
        """Main method for managing the whole process."""
        if not os.path.exists(self.input_file):
            logging.critical(f"Input file '{self.input_file}' not found! Exiting...")
            return
        
        if os.path.exists(self.output_file):
            logging.info(f"Found existing file '{self.output_file}'. Resuming work...")
            df = pd.read_csv(self.output_file)
        else:
            logging.info(f"New output file created '{self.input_file}'.")
            df = pd.read_csv(self.input_file)
        
        financial_columns = ['Revenue', 'Net Income', 'Total Assets', 'Total Liabilities', "Stockholders' Equity"]
        for col in financial_columns:
            if col not in df.columns:
                df[col] = pd.NA

        total_rows = len(df)
        for index, row in df.iterrows():
            if pd.notna(row.get('Revenue')):
                logging.info(f"({index + 1}/{total_rows}) Skipping {row['Symbol']}, data already exists.")
                continue

            logging.info(f"--- ({index + 1}/{total_rows}) Processing {row['Symbol']} (Deal ID: {row['Deal ID']}) ---")
            financials = self._get_financial_data(row['Deal ID'])
            
            if financials:
                for key, value in financials.items():
                    if key in df.columns:
                        df.loc[index, key] = value

            df.to_csv(self.output_file, index=False)
            logging.info(f"Progress saved. Processed {index + 1} z {total_rows}.")

        logging.info("All data succesfully downloaded and saved.")