import time
import re
import os
import requests
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options

# --- CONFIGURATION ---
ELO_GROUPS = {
    "beginner": {"min": 300,  "max": 600},
    "intermediate": {"min": 1500, "max": 1600}
}
GAMES_PER_GROUP = 10
DOWNLOAD_DIR = "pgn_data"

def get_ids_via_selenium(min_rating, max_rating, limit):
    # 1. Construct the Search URL
    url = f"https://lichess.org/games/search?ratingMin={min_rating}&ratingMax={max_rating}&sort.field=d&sort.order=desc"
    
    # 2. Launch Browser (Visible mode so you can see it working)
    service = Service('/usr/bin/chromedriver')
    options = Options()
    # options.add_argument("--headless")  # Uncomment if you want it invisible
    
    driver = webdriver.Chrome(service=service, options=options)
    driver.get(url)
    print(f"[*] Navigating to: {url}")
    
    # 3. Scroll Loop
    collected_ids = set()
    scroll_attempts = 0
    
    while len(collected_ids) < limit and scroll_attempts < 10:
        # Scroll to bottom
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2) # Wait for content to load
        
        # Parse current page state
        soup = BeautifulSoup(driver.page_source, "html.parser")
        
        # Regex to find links like /abc12345/black or /abc12345/white
        # Lichess IDs are 8 alphanumeric characters
        links = soup.find_all('a', href=re.compile(r'^/[a-zA-Z0-9]{8}/(white|black)$'))
        
        for link in links:
            href = link['href']
            # Extract ID (remove leading / and trailing color)
            game_id = href.split('/')[1]
            collected_ids.add(game_id)
            
        print(f"    Found {len(collected_ids)} unique IDs so far...")
        scroll_attempts += 1
        
    driver.quit()
    return list(collected_ids)[:limit]

def download_pgn(game_id):
    # Uses the direct download link (standard HTTP, not API)
    url = f"https://lichess.org/game/export/{game_id}?evals=0&clocks=0"
    try:
        r = requests.get(url)
        if r.status_code == 200:
            return r.text
    except:
        pass
    return None

if __name__ == "__main__":
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

    for group, ratings in ELO_GROUPS.items():
        print(f"\n--- Scraping {group} ({ratings['min']}-{ratings['max']}) ---")
        ids = get_ids_via_selenium(ratings['min'], ratings['max'], GAMES_PER_GROUP)
        
        save_file = f"{DOWNLOAD_DIR}/{group}.pgn"
        with open(save_file, "w") as f:
            for gid in ids:
                pgn = download_pgn(gid)
                if pgn:
                    f.write(pgn + "\n\n")
                    print(f"    Downloaded: {gid}")
                    time.sleep(0.5) # Polite delay
