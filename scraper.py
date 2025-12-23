import requests
import time
import os

# --- CONFIGURATION ---
# The API uses buckets: '400' covers 0-999, '1600' covers 1600-1799
ELO_GROUPS = {
    "beginner": {"rating_bucket": 400},    # Represents low Elo (400-1000)
    "intermediate": {"rating_bucket": 1600} # Represents 1600-1800
}
GAMES_TO_DOWNLOAD = 10
DOWNLOAD_DIR = "pgn_data"

def get_game_ids_from_explorer(rating_bucket):
    """
    Hits the Lichess Explorer API to find recent games by rating.
    """
    # speeds: blitz, rapid, classical (avoids bullet/hyperbullet for better analysis)
    url = "https://explorer.lichess.ovh/lichess"
    params = {
        "variant": "standard",
        "speeds": "blitz,rapid,classical",
        "ratings": rating_bucket, 
        "fen": "startpos", # Starting position of chess
        "recentGames": GAMES_TO_DOWNLOAD
    }

    print(f"[*] Fetching game list for rating bucket: {rating_bucket}...")
    try:
        response = requests.get(url, params=params)
        data = response.json()
        
        # Extract Game IDs from the 'recentGames' list
        game_ids = [game['id'] for game in data.get('recentGames', [])]
        return game_ids
    except Exception as e:
        print(f"[!] API Request Failed: {e}")
        return []

def download_pgn(game_id):
    url = f"https://lichess.org/game/export/{game_id}?evals=0&clocks=0"
    try:
        response = requests.get(url)
        if response.status_code == 200:
            return response.text
    except Exception:
        pass
    return None

if __name__ == "__main__":
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

    for group_name, config in ELO_GROUPS.items():
        print(f"\n--- Processing Group: {group_name} ---")
        
        ids = get_game_ids_from_explorer(config['rating_bucket'])
        
        # If the API returns fewer than we want, we just accept it (usually returns 4-10 recent games)
        print(f"    Found {len(ids)} recent games.")
        
        save_path = f"{DOWNLOAD_DIR}/{group_name}.pgn"
        with open(save_path, "w") as f:
            count = 0
            for g_id in ids:
                pgn = download_pgn(g_id)
                if pgn:
                    f.write(pgn + "\n\n")
                    count += 1
                    print(f"    Downloaded: {g_id}")
                    time.sleep(0.5) # Be polite
        
        print(f"Saved {count} games to {save_path}")
