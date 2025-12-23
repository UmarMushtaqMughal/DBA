import requests
import time
import os

# --- CONFIGURATION ---
# "ratings": [400] means 0-999 Elo. [1600] means 1600-1799 Elo.
ELO_GROUPS = {
    "beginner_300_elo": {"rating_bucket": [400]}, 
    "intermediate_1500_elo": {"rating_bucket": [1600]} 
}
GAMES_TO_DOWNLOAD = 10
DOWNLOAD_DIR = "pgn_data"

def get_game_ids(rating_buckets):
    """
    Asks the Public Lichess Explorer for recent game IDs.
    No login required.
    """
    url = "https://explorer.lichess.ovh/lichess"
    params = {
        "variant": "standard",
        "speeds": "blitz,rapid,classical", # Avoid bullet games (too chaotic)
        "ratings": rating_buckets,
        "fen": "startpos", # From the starting position
        "recentGames": GAMES_TO_DOWNLOAD
    }

    try:
        response = requests.get(url, params=params)
        data = response.json()
        # Extract just the Game IDs
        return [g['id'] for g in data.get('recentGames', [])]
    except Exception as e:
        print(f"[!] Connection failed: {e}")
        return []

def download_pgn(game_id):
    # Public export URL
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

    for group_name, config in ELO_GROUPS.items():
        print(f"\n--- Finding Games for: {group_name} ---")
        ids = get_game_ids(config['rating_bucket'])
        print(f"    Found {len(ids)} recent games.")
        
        save_path = f"{DOWNLOAD_DIR}/{group_name}.pgn"
        with open(save_path, "w") as f:
            for g_id in ids:
                pgn = download_pgn(g_id)
                if pgn:
                    f.write(pgn + "\n\n")
                    print(f"    Downloaded: {g_id}")
                    time.sleep(0.5) # Polite delay
        
        print(f"    Saved to {save_path}")
