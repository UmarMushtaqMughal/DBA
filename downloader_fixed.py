import requests
import time
import os

# --- CONFIGURATION ---
# Correct Lichess Explorer buckets: 600, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500
ELO_GROUPS = {
    "beginner": {"ratings": [600]},     # Covers 0-999 Elo
    "intermediate": {"ratings": [1600]} # Covers 1600-1799 Elo
}
GAMES_TO_DOWNLOAD = 10
DOWNLOAD_DIR = "pgn_data"

# Lichess REQURES a User-Agent to identify your script
HEADERS = {
    "User-Agent": "ArchLinuxResearchProject/1.0 (contact@example.com)"
}

def get_game_ids(rating_list):
    url = "https://explorer.lichess.ovh/lichess"
    params = {
        "variant": "standard",
        "speeds": "blitz,rapid",
        "ratings": rating_list, 
        "fen": "startpos", 
        "recentGames": GAMES_TO_DOWNLOAD
    }

    try:
        response = requests.get(url, params=params, headers=HEADERS)
        
        # If blocked or error, print the raw text to see why
        if response.status_code != 200:
            print(f"[!] API Error {response.status_code}: {response.text}")
            return []
            
        data = response.json()
        return [g['id'] for g in data.get('recentGames', [])]
        
    except Exception as e:
        print(f"[!] Connection failed: {e}")
        return []

def download_pgn(game_id):
    url = f"https://lichess.org/game/export/{game_id}?evals=0&clocks=0"
    try:
        r = requests.get(url, headers=HEADERS) # Headers here too!
        if r.status_code == 200:
            return r.text
    except:
        pass
    return None

if __name__ == "__main__":
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

    for group_name, config in ELO_GROUPS.items():
        print(f"\n--- Finding Games for: {group_name} ---")
        ids = get_game_ids(config['ratings'])
        
        if not ids:
            print("    No games found. (Did the API block us?)")
            continue

        print(f"    Found {len(ids)} recent games.")
        
        save_path = f"{DOWNLOAD_DIR}/{group_name}.pgn"
        with open(save_path, "w") as f:
            for g_id in ids:
                pgn = download_pgn(g_id)
                if pgn:
                    f.write(pgn + "\n\n")
                    print(f"    Downloaded: {g_id}")
                    time.sleep(1) # IMPORTANT: Wait 1s to respect rate limits
        
        print(f"    Saved to {save_path}")
