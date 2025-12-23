#!/usr/bin/env python3
"""
Preload Games from Lichess Database
====================================
Extracts 10,000 games from the USB database and caches them locally
for fast access by the web application.

This creates a local SQLite cache so the app runs fast without USB access.

Usage:
    python preload_games.py              # Preload 10,000 games
    python preload_games.py --count 5000 # Custom count
    python preload_games.py --status     # Check current cache status
"""

import subprocess
import random
import argparse
import os
import re
import sys
import glob
import sqlite3
import json
from datetime import datetime
from pathlib import Path

# --- CONFIGURATION ---
LICHESS_DB_PATTERN = "/run/*/*/*/lichess*.pgn.zst"
CACHE_DB = "games_cache.db"
PGN_DATA_DIR = "pgn_data"

# ELO brackets to extract from (balanced distribution)
ELO_BRACKETS = [
    (600, 900, "Beginner", 1500),
    (900, 1200, "Casual", 2000),
    (1200, 1500, "Intermediate", 2500),
    (1500, 1800, "Club Player", 2000),
    (1800, 2100, "Advanced", 1500),
    (2100, 2500, "Expert/Master", 500),
]

# Total default: 10,000 games
DEFAULT_TOTAL_GAMES = 10000


def find_database():
    """Find the Lichess database using glob pattern."""
    matches = glob.glob(LICHESS_DB_PATTERN)
    return matches[0] if matches else None


def init_cache_db():
    """Initialize the local cache database."""
    conn = sqlite3.connect(CACHE_DB)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS games (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            game_id TEXT UNIQUE,
            pgn_text TEXT NOT NULL,
            white_name TEXT,
            black_name TEXT,
            white_elo INTEGER,
            black_elo INTEGER,
            avg_elo INTEGER,
            elo_bracket TEXT,
            opening TEXT,
            eco TEXT,
            result TEXT,
            time_control TEXT,
            date TEXT,
            termination TEXT,
            move_count INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_elo ON games(avg_elo)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_bracket ON games(elo_bracket)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_opening ON games(opening)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_eco ON games(eco)
    ''')
    
    conn.commit()
    return conn


def parse_pgn_headers(pgn_text):
    """Extract metadata from PGN text."""
    headers = {}
    
    patterns = {
        'game_id': r'\[Site "https://lichess\.org/([^"]+)"\]',
        'white_name': r'\[White "([^"]+)"\]',
        'black_name': r'\[Black "([^"]+)"\]',
        'white_elo': r'\[WhiteElo "(\d+)"\]',
        'black_elo': r'\[BlackElo "(\d+)"\]',
        'opening': r'\[Opening "([^"]+)"\]',
        'eco': r'\[ECO "([^"]+)"\]',
        'result': r'\[Result "([^"]+)"\]',
        'time_control': r'\[TimeControl "([^"]+)"\]',
        'date': r'\[Date "([^"]+)"\]',
        'termination': r'\[Termination "([^"]+)"\]',
    }
    
    for key, pattern in patterns.items():
        match = re.search(pattern, pgn_text)
        if match:
            headers[key] = match.group(1)
    
    # Calculate average ELO
    if headers.get('white_elo') and headers.get('black_elo'):
        headers['white_elo'] = int(headers['white_elo'])
        headers['black_elo'] = int(headers['black_elo'])
        headers['avg_elo'] = (headers['white_elo'] + headers['black_elo']) // 2
    
    # Count moves
    moves_match = re.search(r'\n\n(.+)$', pgn_text, re.DOTALL)
    if moves_match:
        move_text = moves_match.group(1)
        headers['move_count'] = len(re.findall(r'\d+\.', move_text))
    
    return headers


def get_elo_bracket_label(elo):
    """Get bracket label for an ELO rating."""
    for elo_min, elo_max, label, _ in ELO_BRACKETS:
        if elo_min <= elo < elo_max:
            return label
    return "Unknown"


def stream_games_from_zst(db_path, elo_min, elo_max, max_games, sample_rate=0.05):
    """Stream games from compressed database."""
    process = subprocess.Popen(
        ['zstd', '-d', '-c', db_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1024*1024
    )
    
    games_found = 0
    games_scanned = 0
    current_game = []
    in_headers = True
    current_headers = ""
    
    try:
        for line in process.stdout:
            if line.startswith('[Event '):
                if current_game:
                    games_scanned += 1
                    
                    if random.random() < sample_rate:
                        # Check ELO
                        white_match = re.search(r'\[WhiteElo "(\d+)"\]', current_headers)
                        black_match = re.search(r'\[BlackElo "(\d+)"\]', current_headers)
                        
                        if white_match and black_match:
                            avg_elo = (int(white_match.group(1)) + int(black_match.group(1))) // 2
                            
                            if elo_min <= avg_elo <= elo_max:
                                game_text = ''.join(current_game)
                                games_found += 1
                                yield game_text
                                
                                if games_found >= max_games:
                                    break
                
                current_game = [line]
                current_headers = line
                in_headers = True
            else:
                current_game.append(line)
                if in_headers and line.startswith('['):
                    current_headers += line
                elif line.strip() == '':
                    in_headers = False
                    
    except KeyboardInterrupt:
        print("\n⚠️  Interrupted")
    finally:
        process.terminate()
        process.wait()
    
    return games_found


def preload_games(total_games=DEFAULT_TOTAL_GAMES):
    """
    Preload games from the Lichess database into local cache.
    Distributes games across ELO brackets.
    """
    db_path = find_database()
    if not db_path:
        print("❌ ERROR: Lichess database not found!")
        print(f"   Pattern: {LICHESS_DB_PATTERN}")
        print("   Make sure your USB drive is mounted.")
        return False
    
    size_gb = os.path.getsize(db_path) / (1024**3)
    print(f"✓ Found database: {db_path}")
    print(f"  Size: {size_gb:.1f} GB")
    
    # Initialize cache
    conn = init_cache_db()
    cursor = conn.cursor()
    
    # Check current count
    cursor.execute("SELECT COUNT(*) FROM games")
    current_count = cursor.fetchone()[0]
    print(f"\n📊 Current cache: {current_count} games")
    
    # Calculate games per bracket
    total_weight = sum(count for _, _, _, count in ELO_BRACKETS)
    
    print(f"\n🎯 Target: {total_games} total games")
    print("=" * 60)
    
    total_added = 0
    
    for elo_min, elo_max, label, weight in ELO_BRACKETS:
        # Calculate target for this bracket
        target = int((weight / total_weight) * total_games)
        
        # Check existing games in this bracket
        cursor.execute(
            "SELECT COUNT(*) FROM games WHERE avg_elo >= ? AND avg_elo < ?",
            (elo_min, elo_max)
        )
        existing = cursor.fetchone()[0]
        needed = max(0, target - existing)
        
        if needed == 0:
            print(f"✓ {label} ({elo_min}-{elo_max}): {existing}/{target} games (complete)")
            continue
        
        print(f"\n>>> {label} ({elo_min}-{elo_max}): extracting {needed} games...")
        
        added = 0
        for pgn_text in stream_games_from_zst(db_path, elo_min, elo_max, needed, sample_rate=0.1):
            headers = parse_pgn_headers(pgn_text)
            
            if not headers.get('game_id'):
                continue
            
            try:
                cursor.execute('''
                    INSERT OR IGNORE INTO games 
                    (game_id, pgn_text, white_name, black_name, white_elo, black_elo,
                     avg_elo, elo_bracket, opening, eco, result, time_control, date,
                     termination, move_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    headers.get('game_id'),
                    pgn_text,
                    headers.get('white_name'),
                    headers.get('black_name'),
                    headers.get('white_elo'),
                    headers.get('black_elo'),
                    headers.get('avg_elo'),
                    label,
                    headers.get('opening'),
                    headers.get('eco'),
                    headers.get('result'),
                    headers.get('time_control'),
                    headers.get('date'),
                    headers.get('termination'),
                    headers.get('move_count')
                ))
                
                if cursor.rowcount > 0:
                    added += 1
                    total_added += 1
                    
                    if added % 100 == 0:
                        conn.commit()
                        print(f"    Added {added}/{needed}...")
                        
            except sqlite3.Error as e:
                continue
        
        conn.commit()
        print(f"    ✓ Added {added} games")
    
    # Final stats
    cursor.execute("SELECT COUNT(*) FROM games")
    final_count = cursor.fetchone()[0]
    
    cursor.execute("""
        SELECT elo_bracket, COUNT(*) as count, 
               AVG(avg_elo) as avg_elo,
               MIN(avg_elo) as min_elo,
               MAX(avg_elo) as max_elo
        FROM games 
        GROUP BY elo_bracket
        ORDER BY avg_elo
    """)
    bracket_stats = cursor.fetchall()
    
    conn.close()
    
    print("\n" + "=" * 60)
    print("📊 CACHE SUMMARY")
    print("=" * 60)
    print(f"Total games: {final_count}")
    print(f"Added this session: {total_added}")
    print(f"Cache file: {CACHE_DB} ({os.path.getsize(CACHE_DB) / (1024*1024):.1f} MB)")
    print()
    print("Distribution by ELO bracket:")
    for bracket, count, avg, min_elo, max_elo in bracket_stats:
        print(f"  {bracket:15} | {count:5} games | ELO {min_elo}-{max_elo} (avg: {avg:.0f})")
    
    return True


def show_status():
    """Show current cache status."""
    if not os.path.exists(CACHE_DB):
        print("❌ No cache database found.")
        print(f"   Run: python preload_games.py")
        return
    
    conn = sqlite3.connect(CACHE_DB)
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM games")
    total = cursor.fetchone()[0]
    
    print("\n" + "=" * 60)
    print("📊 GAMES CACHE STATUS")
    print("=" * 60)
    print(f"Cache file: {CACHE_DB}")
    print(f"Size: {os.path.getsize(CACHE_DB) / (1024*1024):.1f} MB")
    print(f"Total games: {total}")
    
    cursor.execute("""
        SELECT elo_bracket, COUNT(*) as count, 
               ROUND(AVG(avg_elo)) as avg_elo,
               MIN(avg_elo) as min_elo,
               MAX(avg_elo) as max_elo
        FROM games 
        GROUP BY elo_bracket
        ORDER BY min_elo
    """)
    
    print("\nDistribution:")
    for bracket, count, avg, min_elo, max_elo in cursor.fetchall():
        bar = "█" * (count // 100)
        print(f"  {bracket:15} | {count:5} | {bar}")
    
    cursor.execute("""
        SELECT opening, COUNT(*) as count
        FROM games
        WHERE opening IS NOT NULL
        GROUP BY opening
        ORDER BY count DESC
        LIMIT 5
    """)
    
    print("\nTop 5 Openings:")
    for opening, count in cursor.fetchall():
        print(f"  {opening[:40]:40} | {count}")
    
    conn.close()


def main():
    parser = argparse.ArgumentParser(
        description="Preload games from Lichess database into local cache"
    )
    parser.add_argument('--count', type=int, default=DEFAULT_TOTAL_GAMES,
                        help=f'Total games to preload (default: {DEFAULT_TOTAL_GAMES})')
    parser.add_argument('--status', action='store_true',
                        help='Show current cache status')
    parser.add_argument('--clear', action='store_true',
                        help='Clear the cache and start fresh')
    
    args = parser.parse_args()
    
    print()
    print("=" * 60)
    print("  Lichess Games Preloader")
    print("  Fast local cache for chess analytics")
    print("=" * 60)
    
    if args.status:
        show_status()
        return
    
    if args.clear:
        if os.path.exists(CACHE_DB):
            os.remove(CACHE_DB)
            print("✓ Cache cleared")
        return
    
    preload_games(args.count)
    
    print("\n✅ Preload complete! The web app will now use local cache.")
    print("   Start the app with: python app.py")


if __name__ == "__main__":
    main()
