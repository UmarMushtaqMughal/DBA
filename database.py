"""
Chess Analytics Database
========================
SQLite database for storing analyzed games and aggregate statistics.
Enables fast querying, filtering, and historical analysis.
"""

import sqlite3
import json
import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from contextlib import contextmanager

# Database path
DB_PATH = "chess_analytics.db"


def get_db_path():
    """Get the database path."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_PATH)


@contextmanager
def get_connection():
    """Context manager for database connections."""
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_database():
    """Initialize the database schema."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Games table - stores analyzed game metadata
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS games (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                game_id TEXT UNIQUE,
                site TEXT,
                date TEXT,
                event TEXT,
                opening TEXT,
                eco TEXT,
                time_control TEXT,
                result TEXT,
                termination TEXT,
                white_name TEXT,
                white_elo INTEGER,
                white_acpl REAL,
                white_accuracy REAL,
                white_blunders INTEGER,
                white_mistakes INTEGER,
                white_inaccuracies INTEGER,
                white_great_moves INTEGER,
                white_total_moves INTEGER,
                black_name TEXT,
                black_elo INTEGER,
                black_acpl REAL,
                black_accuracy REAL,
                black_blunders INTEGER,
                black_mistakes INTEGER,
                black_inaccuracies INTEGER,
                black_great_moves INTEGER,
                black_total_moves INTEGER,
                avg_elo INTEGER,
                opening_acpl_white REAL,
                opening_acpl_black REAL,
                middlegame_acpl_white REAL,
                middlegame_acpl_black REAL,
                endgame_acpl_white REAL,
                endgame_acpl_black REAL,
                moves_json TEXT,
                analyzed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # ELO bracket statistics table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS elo_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                elo_min INTEGER,
                elo_max INTEGER,
                games_count INTEGER,
                avg_acpl REAL,
                avg_accuracy REAL,
                avg_blunders REAL,
                avg_mistakes REAL,
                avg_inaccuracies REAL,
                opening_acpl REAL,
                middlegame_acpl REAL,
                endgame_acpl REAL,
                common_openings_json TEXT,
                win_rate REAL,
                draw_rate REAL,
                loss_rate REAL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(elo_min, elo_max)
            )
        ''')
        
        # Analysis sessions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS analysis_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_name TEXT,
                source_file TEXT,
                games_analyzed INTEGER,
                elo_range TEXT,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                status TEXT
            )
        ''')
        
        # Create indexes for common queries
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_games_avg_elo ON games(avg_elo)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_games_opening ON games(opening)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_games_date ON games(date)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_games_eco ON games(eco)')
        
        conn.commit()
        print("✓ Database initialized")


def save_game_analysis(analysis) -> bool:
    """
    Save a GameAnalysis object to the database.
    
    Args:
        analysis: GameAnalysis object from analysis_engine
        
    Returns:
        True if saved successfully
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        
        try:
            avg_elo = (analysis.white.elo + analysis.black.elo) // 2
            moves_json = json.dumps([m.to_dict() for m in analysis.moves])
            
            cursor.execute('''
                INSERT OR REPLACE INTO games (
                    game_id, site, date, event, opening, eco, time_control, result, termination,
                    white_name, white_elo, white_acpl, white_accuracy, white_blunders,
                    white_mistakes, white_inaccuracies, white_great_moves, white_total_moves,
                    black_name, black_elo, black_acpl, black_accuracy, black_blunders,
                    black_mistakes, black_inaccuracies, black_great_moves, black_total_moves,
                    avg_elo,
                    opening_acpl_white, opening_acpl_black,
                    middlegame_acpl_white, middlegame_acpl_black,
                    endgame_acpl_white, endgame_acpl_black,
                    moves_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                analysis.game_id, analysis.site, analysis.date, analysis.event,
                analysis.opening, analysis.eco, analysis.time_control, analysis.result, analysis.termination,
                analysis.white.name, analysis.white.elo, analysis.white.acpl, analysis.white.accuracy,
                analysis.white.blunders, analysis.white.mistakes, analysis.white.inaccuracies,
                analysis.white.great_moves, analysis.white.total_moves,
                analysis.black.name, analysis.black.elo, analysis.black.acpl, analysis.black.accuracy,
                analysis.black.blunders, analysis.black.mistakes, analysis.black.inaccuracies,
                analysis.black.great_moves, analysis.black.total_moves,
                avg_elo,
                analysis.opening_phase_acpl.get("white", 0),
                analysis.opening_phase_acpl.get("black", 0),
                analysis.middlegame_phase_acpl.get("white", 0),
                analysis.middlegame_phase_acpl.get("black", 0),
                analysis.endgame_phase_acpl.get("white", 0),
                analysis.endgame_phase_acpl.get("black", 0),
                moves_json
            ))
            
            conn.commit()
            return True
            
        except Exception as e:
            print(f"Error saving game: {e}")
            return False


def get_all_games(limit: int = 100, offset: int = 0, 
                  elo_min: int = None, elo_max: int = None,
                  opening: str = None, eco: str = None) -> List[Dict]:
    """
    Get games with optional filtering.
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        
        query = "SELECT * FROM games WHERE 1=1"
        params = []
        
        if elo_min is not None:
            query += " AND avg_elo >= ?"
            params.append(elo_min)
        if elo_max is not None:
            query += " AND avg_elo <= ?"
            params.append(elo_max)
        if opening:
            query += " AND opening LIKE ?"
            params.append(f"%{opening}%")
        if eco:
            query += " AND eco = ?"
            params.append(eco)
        
        query += " ORDER BY analyzed_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        
        return [dict(row) for row in rows]


def get_game_by_id(game_id: str) -> Optional[Dict]:
    """Get a single game by its ID."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM games WHERE game_id = ?", (game_id,))
        row = cursor.fetchone()
        
        if row:
            game = dict(row)
            # Parse moves JSON
            if game.get('moves_json'):
                game['moves'] = json.loads(game['moves_json'])
            return game
        return None


def get_elo_distribution() -> List[Dict]:
    """Get count of games by ELO bracket."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT 
                CASE 
                    WHEN avg_elo < 800 THEN '0-800'
                    WHEN avg_elo < 1000 THEN '800-1000'
                    WHEN avg_elo < 1200 THEN '1000-1200'
                    WHEN avg_elo < 1400 THEN '1200-1400'
                    WHEN avg_elo < 1600 THEN '1400-1600'
                    WHEN avg_elo < 1800 THEN '1600-1800'
                    WHEN avg_elo < 2000 THEN '1800-2000'
                    WHEN avg_elo < 2200 THEN '2000-2200'
                    ELSE '2200+'
                END as elo_bracket,
                COUNT(*) as count,
                AVG(white_acpl + black_acpl) / 2 as avg_acpl,
                AVG(white_accuracy + black_accuracy) / 2 as avg_accuracy
            FROM games
            GROUP BY elo_bracket
            ORDER BY MIN(avg_elo)
        ''')
        
        return [dict(row) for row in cursor.fetchall()]


def get_aggregate_stats() -> Dict:
    """Get overall aggregate statistics."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                COUNT(*) as total_games,
                AVG(avg_elo) as avg_elo,
                AVG((white_acpl + black_acpl) / 2) as avg_acpl,
                AVG((white_accuracy + black_accuracy) / 2) as avg_accuracy,
                AVG(white_blunders + black_blunders) as avg_blunders_per_game,
                AVG(white_mistakes + black_mistakes) as avg_mistakes_per_game,
                MIN(avg_elo) as min_elo,
                MAX(avg_elo) as max_elo
            FROM games
        ''')
        
        row = cursor.fetchone()
        return dict(row) if row else {}


def get_opening_stats(limit: int = 20) -> List[Dict]:
    """Get statistics by opening."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT 
                opening,
                eco,
                COUNT(*) as games_count,
                AVG((white_acpl + black_acpl) / 2) as avg_acpl,
                AVG((white_accuracy + black_accuracy) / 2) as avg_accuracy,
                SUM(CASE WHEN result = '1-0' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as white_win_rate,
                SUM(CASE WHEN result = '0-1' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as black_win_rate,
                SUM(CASE WHEN result = '1/2-1/2' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as draw_rate
            FROM games
            WHERE opening IS NOT NULL AND opening != ''
            GROUP BY opening
            ORDER BY games_count DESC
            LIMIT ?
        ''', (limit,))
        
        return [dict(row) for row in cursor.fetchall()]


def get_elo_comparison_data() -> List[Dict]:
    """Get data for ELO comparison charts."""
    brackets = [
        (0, 800, "Beginner"),
        (800, 1200, "Casual"),
        (1200, 1600, "Intermediate"),
        (1600, 2000, "Advanced"),
        (2000, 2400, "Expert"),
        (2400, 3000, "Master")
    ]
    
    results = []
    
    with get_connection() as conn:
        cursor = conn.cursor()
        
        for elo_min, elo_max, label in brackets:
            cursor.execute('''
                SELECT 
                    COUNT(*) as games_count,
                    AVG((white_acpl + black_acpl) / 2) as avg_acpl,
                    AVG((white_accuracy + black_accuracy) / 2) as avg_accuracy,
                    AVG(white_blunders + black_blunders) / 2 as avg_blunders,
                    AVG(white_mistakes + black_mistakes) / 2 as avg_mistakes,
                    AVG((opening_acpl_white + opening_acpl_black) / 2) as opening_acpl,
                    AVG((middlegame_acpl_white + middlegame_acpl_black) / 2) as middlegame_acpl,
                    AVG((endgame_acpl_white + endgame_acpl_black) / 2) as endgame_acpl
                FROM games
                WHERE avg_elo >= ? AND avg_elo < ?
            ''', (elo_min, elo_max))
            
            row = cursor.fetchone()
            if row and row['games_count'] > 0:
                results.append({
                    'label': label,
                    'elo_range': f"{elo_min}-{elo_max}",
                    'elo_min': elo_min,
                    'elo_max': elo_max,
                    **dict(row)
                })
    
    return results


def get_time_control_stats() -> List[Dict]:
    """Get statistics by time control."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT 
                time_control,
                COUNT(*) as games_count,
                AVG((white_acpl + black_acpl) / 2) as avg_acpl,
                AVG((white_accuracy + black_accuracy) / 2) as avg_accuracy,
                AVG(white_blunders + black_blunders) as avg_blunders
            FROM games
            WHERE time_control IS NOT NULL AND time_control != ''
            GROUP BY time_control
            ORDER BY games_count DESC
            LIMIT 10
        ''')
        
        return [dict(row) for row in cursor.fetchall()]


def get_dashboard_summary() -> Dict:
    """Get summary data for the dashboard."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Total games
        cursor.execute("SELECT COUNT(*) as total FROM games")
        total = cursor.fetchone()['total']
        
        # Recent games
        cursor.execute('''
            SELECT game_id, white_name, black_name, white_elo, black_elo, 
                   opening, result, white_accuracy, black_accuracy, analyzed_at
            FROM games 
            ORDER BY analyzed_at DESC 
            LIMIT 5
        ''')
        recent = [dict(row) for row in cursor.fetchall()]
        
        # Worst blunders
        cursor.execute('''
            SELECT game_id, white_name, black_name, 
                   white_blunders + black_blunders as total_blunders,
                   avg_elo, opening
            FROM games 
            ORDER BY total_blunders DESC 
            LIMIT 5
        ''')
        worst_games = [dict(row) for row in cursor.fetchall()]
        
        # Best accuracy games
        cursor.execute('''
            SELECT game_id, white_name, black_name,
                   (white_accuracy + black_accuracy) / 2 as avg_accuracy,
                   avg_elo, opening
            FROM games 
            WHERE white_accuracy > 0 AND black_accuracy > 0
            ORDER BY avg_accuracy DESC 
            LIMIT 5
        ''')
        best_games = [dict(row) for row in cursor.fetchall()]
        
        return {
            'total_games': total,
            'recent_games': recent,
            'worst_blunder_games': worst_games,
            'highest_accuracy_games': best_games
        }


def clear_database():
    """Clear all data from the database."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM games")
        cursor.execute("DELETE FROM elo_stats")
        cursor.execute("DELETE FROM analysis_sessions")
        conn.commit()
        print("✓ Database cleared")


# ============================================================
# GAMES CACHE FUNCTIONS (for fast preloaded data)
# ============================================================

CACHE_DB = "games_cache.db"

def get_cache_path():
    """Get the cache database path."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), CACHE_DB)


def cache_exists():
    """Check if the games cache exists."""
    return os.path.exists(get_cache_path())


def get_cache_stats() -> Dict:
    """Get statistics about the games cache."""
    if not cache_exists():
        return {'exists': False, 'total_games': 0}
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as total FROM games")
    total = cursor.fetchone()['total']
    
    cursor.execute("""
        SELECT elo_bracket, COUNT(*) as count 
        FROM games 
        GROUP BY elo_bracket 
        ORDER BY MIN(avg_elo)
    """)
    brackets = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return {
        'exists': True,
        'total_games': total,
        'brackets': brackets,
        'cache_file': CACHE_DB
    }


def get_cached_games(limit: int = 100, offset: int = 0,
                     elo_min: int = None, elo_max: int = None,
                     opening: str = None, eco: str = None,
                     bracket: str = None) -> List[Dict]:
    """
    Get games from the preloaded cache (fast).
    """
    if not cache_exists():
        return []
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = "SELECT * FROM games WHERE 1=1"
    params = []
    
    if elo_min is not None:
        query += " AND avg_elo >= ?"
        params.append(elo_min)
    if elo_max is not None:
        query += " AND avg_elo <= ?"
        params.append(elo_max)
    if opening:
        query += " AND opening LIKE ?"
        params.append(f"%{opening}%")
    if eco:
        query += " AND eco = ?"
        params.append(eco)
    if bracket:
        query += " AND elo_bracket = ?"
        params.append(bracket)
    
    query += " ORDER BY avg_elo LIMIT ? OFFSET ?"
    params.extend([limit, offset])
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    return [dict(row) for row in rows]


def get_cached_game_pgn(game_id: str) -> Optional[str]:
    """Get raw PGN text for a game from cache."""
    if not cache_exists():
        return None
    
    conn = sqlite3.connect(get_cache_path())
    cursor = conn.cursor()
    cursor.execute("SELECT pgn_text FROM games WHERE game_id = ?", (game_id,))
    row = cursor.fetchone()
    conn.close()
    
    return row[0] if row else None


def get_cached_game_by_id(game_id: str) -> Optional[Dict]:
    """Get a single game from cache by ID."""
    if not cache_exists():
        return None
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM games WHERE game_id = ?", (game_id,))
    row = cursor.fetchone()
    conn.close()
    
    return dict(row) if row else None


def get_cached_elo_distribution() -> List[Dict]:
    """Get ELO distribution from cache."""
    if not cache_exists():
        return []
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT 
            elo_bracket,
            COUNT(*) as count,
            MIN(avg_elo) as min_elo,
            MAX(avg_elo) as max_elo,
            AVG(avg_elo) as avg_elo
        FROM games
        GROUP BY elo_bracket
        ORDER BY min_elo
    ''')
    
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return results


def get_cached_openings(limit: int = 20) -> List[Dict]:
    """Get opening statistics from cache."""
    if not cache_exists():
        return []
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT 
            opening,
            eco,
            COUNT(*) as games_count,
            AVG(avg_elo) as avg_elo,
            SUM(CASE WHEN result = '1-0' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as white_win_rate,
            SUM(CASE WHEN result = '0-1' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as black_win_rate,
            SUM(CASE WHEN result = '1/2-1/2' THEN 1 ELSE 0 END) * 100.0 / COUNT(*) as draw_rate
        FROM games
        WHERE opening IS NOT NULL
        GROUP BY opening
        ORDER BY games_count DESC
        LIMIT ?
    ''', (limit,))
    
    results = [dict(row) for row in cursor.fetchall()]
    conn.close()
    
    return results


def get_random_cached_game(elo_min: int = None, elo_max: int = None) -> Optional[Dict]:
    """Get a random game from cache."""
    if not cache_exists():
        return None
    
    conn = sqlite3.connect(get_cache_path())
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    query = "SELECT * FROM games WHERE 1=1"
    params = []
    
    if elo_min is not None:
        query += " AND avg_elo >= ?"
        params.append(elo_min)
    if elo_max is not None:
        query += " AND avg_elo <= ?"
        params.append(elo_max)
    
    query += " ORDER BY RANDOM() LIMIT 1"
    
    cursor.execute(query, params)
    row = cursor.fetchone()
    conn.close()
    
    return dict(row) if row else None


# Initialize on import
if not os.path.exists(get_db_path()):
    init_database()
