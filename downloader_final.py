import requests
import time
import os

# --- CONFIGURATION ---
# "600" bucket covers 0-999 (Beginner)
# "1600" bucket covers 1600-1799 (Intermediate)
ELO_GROUPS = {
    "beginner": {"ratings": [600]},     
    "intermediate": {"ratings": [1600]} 
}

GAMES_TO_DOWNLOAD = 10
DOWNLOAD_DIR = "pgn_data"

# Lichess User-Agent Policy (Strictly Required)
HEADERS = {
    "User-Agent": "ArchLinuxResearchProject/1.0 (contact@example.com)"
}

# The Standard Chess Starting Position in FEN format
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

def get_game_ids(rating_list):
    url = "https://explorer.lichess.ovh/lichess"
    
    params = {
        "variant": "standard",
        "speeds": "blitz,rapid",
        "ratings": rating_list, 
        "fen": START_FEN,  # <--- FIXED: Now using actual FEN code
        "recentGames": GAMES_TO_DOWNLOAD
    }

    try:
        response = requests.get(url, params=params, headers=HEADERS)
        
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
        # Be polite with rate limits
        r = requests.get(url, headers=HEADERS)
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
            print("    No games found.")
            continue

        print(f"    Found {len(ids)} recent games. Downloading...")
        
        save_path = f"{DOWNLOAD_DIR}/{group_name}.pgn"
        with open(save_path, "w") as f:
            for g_id in ids:
                pgn = download_pgn(g_id)
                if pgn:
                    f.write(pgn + "\n\n")
                    print(f"    Downloaded: {g_id}")
                    time.sleep(1.5) # Wait 1.5s to be extra safe
        
        print(f"    Saved to {save_path}")
