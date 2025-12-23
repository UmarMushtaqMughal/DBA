#!/usr/bin/env python3
"""
Lichess Database Loader
=======================
Integrates the massive Lichess monthly database (ZST compressed) with your chess analysis tools.

Features:
- Stream-reads compressed .zst files without full extraction
- Filters games by ELO range
- Extracts random samples for analysis
- Saves filtered games to local PGN files for use with analyzer.py and chess_app.py

Usage:
    python lichess_db_loader.py --help
    python lichess_db_loader.py --elo-min 800 --elo-max 1200 --count 50
    python lichess_db_loader.py --elo-min 1800 --elo-max 2200 --count 30 --output masters.pgn
"""

import subprocess
import random
import argparse
import os
import re
import sys
import glob
from pathlib import Path

# --- CONFIGURATION ---
# Glob pattern to find the Lichess database on USB drive
# This automatically finds the database even if mount point changes
LICHESS_DB_PATTERN = "/run/*/*/*/lichess*.pgn.zst"

# Output directory for extracted games
OUTPUT_DIR = "pgn_data"

# Default settings - INCREASED for comprehensive analysis
DEFAULT_ELO_MIN = 800
DEFAULT_ELO_MAX = 1200
DEFAULT_GAME_COUNT = 50  # Increased from 20
DEFAULT_OUTPUT = "lichess_extracted.pgn"


def find_database():
    """
    Find the Lichess database using glob pattern.
    This allows the database to be found even if the mount point changes.
    """
    matches = glob.glob(LICHESS_DB_PATTERN)
    if matches:
        # Return the first match (usually there's only one)
        return matches[0]
    return None


def check_database_exists():
    """Verify the database file is accessible."""
    db_path = find_database()
    
    if not db_path:
        print(f"❌ ERROR: Database not found!")
        print(f"   Searched pattern: {LICHESS_DB_PATTERN}")
        print()
        print("Make sure your USB drive is mounted!")
        print("Check with: ls -la /run/media/*/")
        return None
    
    size_gb = os.path.getsize(db_path) / (1024**3)
    print(f"✓ Found database: {db_path}")
    print(f"  Size: {size_gb:.1f} GB")
    return db_path


def get_elo_from_headers(header_block):
    """
    Extract average ELO from PGN header block.
    Returns None if ELO info is missing.
    """
    white_elo = None
    black_elo = None
    
    for line in header_block.split('\n'):
        if line.startswith('[WhiteElo'):
            match = re.search(r'"(\d+)"', line)
            if match:
                white_elo = int(match.group(1))
        elif line.startswith('[BlackElo'):
            match = re.search(r'"(\d+)"', line)
            if match:
                black_elo = int(match.group(1))
    
    if white_elo and black_elo:
        return (white_elo + black_elo) // 2
    return None


def stream_games_from_zst(db_path, elo_min, elo_max, max_games, sample_rate=0.01):
    """
    Stream games from compressed database, filtering by ELO.
    
    Args:
        db_path: Path to .zst file
        elo_min: Minimum average ELO
        elo_max: Maximum average ELO  
        max_games: Maximum games to extract
        sample_rate: Probability of considering each game (for random sampling)
    
    Yields:
        Complete PGN game strings
    """
    print(f"\n📖 Streaming from database...")
    print(f"   ELO Range: {elo_min} - {elo_max}")
    print(f"   Target Games: {max_games}")
    print(f"   Sample Rate: {sample_rate*100:.1f}%")
    print()
    
    # Use zstd to decompress and stream to stdout
    process = subprocess.Popen(
        ['zstd', '-d', '-c', db_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        bufsize=1024*1024  # 1MB buffer for efficiency
    )
    
    games_found = 0
    games_scanned = 0
    current_game = []
    in_headers = True
    current_headers = ""
    
    try:
        for line in process.stdout:
            # Detect new game (starts with [Event)
            if line.startswith('[Event '):
                # Process previous game if exists
                if current_game:
                    games_scanned += 1
                    
                    # Random sampling to avoid always getting games from start of month
                    if random.random() < sample_rate:
                        avg_elo = get_elo_from_headers(current_headers)
                        
                        if avg_elo and elo_min <= avg_elo <= elo_max:
                            game_text = ''.join(current_game)
                            games_found += 1
                            
                            # Progress indicator
                            if games_found % 10 == 0:
                                print(f"   Found {games_found}/{max_games} games... (scanned ~{games_scanned:,})")
                            
                            yield game_text
                            
                            if games_found >= max_games:
                                break
                
                # Start new game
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
        print("\n⚠️  Interrupted by user")
    finally:
        process.terminate()
        process.wait()
    
    print(f"\n✓ Extraction complete!")
    print(f"   Scanned: ~{games_scanned:,} games")
    print(f"   Extracted: {games_found} games matching criteria")


def extract_games(elo_min, elo_max, count, output_file, sample_rate=0.01):
    """
    Main extraction function.
    """
    db_path = check_database_exists()
    if not db_path:
        return False
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    output_path = os.path.join(OUTPUT_DIR, output_file)
    
    games_written = 0
    
    with open(output_path, 'w') as f:
        for game_pgn in stream_games_from_zst(db_path, elo_min, elo_max, count, sample_rate):
            f.write(game_pgn)
            f.write('\n')
            games_written += 1
    
    if games_written > 0:
        print(f"\n✅ Saved {games_written} games to: {output_path}")
        print(f"\nNext steps:")
        print(f"   1. Analyze with: python analyzer.py")
        print(f"   2. Review with:  python gamereview.py")
        print(f"   3. Or update chess_app.py to use this file")
        return True
    else:
        print(f"\n❌ No games found matching criteria.")
        print(f"   Try widening the ELO range or increasing sample rate.")
        return False


def quick_extract_presets():
    """
    Extract common ELO brackets for comprehensive analysis.
    INCREASED counts for better statistical analysis.
    """
    presets = [
        ("beginner", 600, 1000, 50),      # Increased from 15
        ("intermediate", 1400, 1700, 50), # Increased from 15
        ("advanced", 1900, 2200, 30),     # Increased from 10
    ]
    
    print("=" * 50)
    print("  Quick Extract: Common ELO Brackets")
    print("=" * 50)
    
    for name, elo_min, elo_max, count in presets:
        print(f"\n>>> Extracting {name.upper()} games ({elo_min}-{elo_max} ELO)...")
        output_file = f"lichess_{name}.pgn"
        extract_games(elo_min, elo_max, count, output_file, sample_rate=0.02)


def main():
    parser = argparse.ArgumentParser(
        description="Extract games from Lichess database by ELO range",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --elo-min 800 --elo-max 1200 --count 50
  %(prog)s --elo-min 1800 --elo-max 2200 --count 30 --output masters.pgn
  %(prog)s --quick   (extracts beginner/intermediate/advanced presets)
        """
    )
    
    parser.add_argument('--elo-min', type=int, default=DEFAULT_ELO_MIN,
                        help=f'Minimum average ELO (default: {DEFAULT_ELO_MIN})')
    parser.add_argument('--elo-max', type=int, default=DEFAULT_ELO_MAX,
                        help=f'Maximum average ELO (default: {DEFAULT_ELO_MAX})')
    parser.add_argument('--count', type=int, default=DEFAULT_GAME_COUNT,
                        help=f'Number of games to extract (default: {DEFAULT_GAME_COUNT})')
    parser.add_argument('--output', type=str, default=DEFAULT_OUTPUT,
                        help=f'Output filename (default: {DEFAULT_OUTPUT})')
    parser.add_argument('--sample-rate', type=float, default=0.02,
                        help='Random sample rate 0-1 (default: 0.02 = 2%%)')
    parser.add_argument('--quick', action='store_true',
                        help='Quick extract preset ELO brackets')
    parser.add_argument('--check', action='store_true',
                        help='Just check if database is accessible')
    
    args = parser.parse_args()
    
    print()
    print("=" * 50)
    print("  Lichess Database Loader")
    print("  Monthly Database: November 2025")
    print("=" * 50)
    
    if args.check:
        db_path = check_database_exists()
        if db_path:
            print(f"\n✅ Database ready to use!")
        return
    
    if args.quick:
        quick_extract_presets()
        return
    
    extract_games(args.elo_min, args.elo_max, args.count, args.output, args.sample_rate)


if __name__ == "__main__":
    main()
