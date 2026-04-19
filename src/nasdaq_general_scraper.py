import pandas as pd
import time
import logging
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

NASDAQ_URL = "https://www.nasdaq.com/market-activity/ipos"

class NasdaqScraper:
    """
    Encapsulates logic for downloading IPO data from nasdaq.com
    """
    def __init__(self, start_year):
        self.start_year = start_year
        self.driver = self._setup_driver()
        self.all_ipos = {}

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

    def _handle_cookies(self):
        """Accepts cookies if shown."""
        try:
            cookie_button = WebDriverWait(self.driver, 15).until(EC.element_to_be_clickable((By.ID, "onetrust-accept-btn-handler")))
            cookie_button.click()
            logging.info("Cookies accepted.")
            time.sleep(2)
        except TimeoutException:
            logging.info("Banner with cookies not found, continuing...")

    def _navigate_to_previous_month(self):
        """Opening and navigating through Nasdaq calendar."""
        try:
            calendar_toggle = WebDriverWait(self.driver, 15).until(
                EC.element_to_be_clickable((By.CLASS_NAME, "jupiter22-date-picker__toggle"))
            )
            calendar_toggle.click()
            time.sleep(0.5)

            date_display = WebDriverWait(self.driver, 10).until(
                EC.visibility_of_element_located((By.CLASS_NAME, "jupiter22-date-picker__month-year"))
            )
            old_date_text = date_display.text

            prev_month_arrow = WebDriverWait(self.driver, 10).until(
                EC.element_to_be_clickable((By.CLASS_NAME, "jupiter22-date-picker__arrow--prev"))
            )
            prev_month_arrow.click()

            WebDriverWait(self.driver, 15).until(
                lambda d: d.find_element(By.CLASS_NAME, "jupiter22-date-picker__month-year").text != old_date_text
            )

            calendar_toggle.click()
            logging.info("Succesfully moved to previous month.")
            time.sleep(2)
            return True
        except Exception as e:
            logging.error(f"Could not switch calendar: {e}")
            return False

    def _parse_ipo_table(self):
        """Processes table encapsulated in shadow DOM."""
        try:
            host_element = WebDriverWait(self.driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".show nsdq-table-sort"))
            )

            shadow_root = host_element.shadow_root
            rows = shadow_root.find_elements(By.CSS_SELECTOR, '.table-row')
            
            if not rows:
                logging.info("No rows found in a table.")
                return []

            monthly_ipos = []
            for row in rows:
                cell_elements = row.find_elements(By.CSS_SELECTOR, '.table-cell')
                cells = [cell.text.strip() for cell in cell_elements]
                if not any(cells): continue 

                ipo_data = {}
                deal_id = None 

                try:
                    link_element = cell_elements[0].find_element(By.TAG_NAME, 'a')
                    href = link_element.get_attribute('href')
                    if href and 'dealId=' in href:
                        deal_id = href.split('dealId=')[1]
                except (NoSuchElementException, IndexError):
                    logging.warning(f"Could not find link Deal ID for row: {cells}")

                try:
                    if len(cells) == 8:
                        ipo_data = {
                            'Symbol': cells[0],
                            'Company Name': cells[1],
                            'Exchange/Market': cells[2],
                            'IPO Price': cells[3],
                            'Shares': cells[4],
                            'Date': cells[5],
                            'Offer Amount': cells[6],
                            'Actions': cells[7]
                        }
                    elif len(cells) == 7:
                        ipo_data = {
                            'Symbol': cells[0],
                            'Company Name': cells[1],
                            'Exchange/Market': cells[2],
                            'IPO Price': cells[3],
                            'Shares': cells[4],
                            'Date': cells[5],        
                            'Offer Amount': cells[6],  
                            'Actions': 'N/A'        
                        }
                        
                    if ipo_data.get('Symbol'):
                        ipo_data['Date'] = datetime.strptime(ipo_data['Date'], '%m/%d/%Y').strftime('%Y-%m-%d')
                        ipo_data['Deal ID'] = deal_id
                        monthly_ipos.append(ipo_data)
                except (ValueError, IndexError) as e:
                    logging.warning(f"Error parsing row: {cells} Error: {e}")
            
            logging.info(f"Processed {len(monthly_ipos)} rows.")
            return monthly_ipos

        except TimeoutException:
            logging.info("Table not found, probably no data this month.")
            return []

    def scrape(self):
        """Main method to start the whole process of data extraction"""
        logging.info(f"Navigating to {NASDAQ_URL}")
        self.driver.get(NASDAQ_URL)
        WebDriverWait(self.driver, 30).until(EC.visibility_of_element_located((By.XPATH, "//h1[contains(text(), 'IPO Calendar')]")))
        logging.info("Site with calendar loaded successfully.")
        self._handle_cookies()

        current_date = datetime.now()

        while current_date.year >= self.start_year:
            logging.info(f"Processing data for: {current_date.strftime('%b %Y')}")

            monthly_ipos = self._parse_ipo_table()
            for ipo in monthly_ipos:
                self.all_ipos[ipo['Symbol']] = ipo
            
            if not self._navigate_to_previous_month():
                logging.error("Navigation to previous month Failed. Ending...")
                break

            new_month = current_date.month - 1
            new_year = current_date.year
            if new_month == 0:
                new_month = 12
                new_year -= 1
            current_date = current_date.replace(year=new_year, month=new_month, day=1)
        
        logging.info(f"Downloading complete. Found {len(self.all_ipos)} unique IPO.")
        return list(self.all_ipos.values())
    
    def save_to_csv(self, ipo_data, output_file):
        """Saves data to csv file."""
        if not ipo_data:
            logging.warning("No IPO data found. Output file is empty.")
            return

        df = pd.DataFrame(ipo_data)
        
        column_order = [
            'Symbol', 
            'Company Name', 
            'Date', 
            'Exchange/Market', 
            'IPO Price', 
            'Shares', 
            'Offer Amount',
            'Actions', 
            'Deal ID'
        ]
        
        final_columns = [col for col in column_order if col in df.columns]
        df = df.reindex(columns=final_columns)

        df.sort_values(by='Date', ascending=False, inplace=True)
        
        df.to_csv(output_file, index=False)
        logging.info(f"Succesfully saved {len(df)} unique IPO records to {output_file}")
