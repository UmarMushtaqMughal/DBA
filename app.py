"""
Chess Business Analytics - Main Web Application
================================================
Comprehensive web application for chess game analysis and visualization.

Features:
- Dashboard with key metrics and charts
- ELO-based analysis comparison
- Game browser with filtering
- Real-time game review with move-by-move analysis
- Export reports and insights
"""

import os
import re
import io
import json
import glob
import subprocess
from datetime import datetime
from flask import Flask, render_template, request, jsonify, send_file
import chess.pgn

# Local imports
from analysis_engine import ChessAnalyzer, calculate_elo_bracket_stats
from database import (
    init_database, save_game_analysis, get_all_games, get_game_by_id,
    get_elo_distribution, get_aggregate_stats, get_opening_stats,
    get_elo_comparison_data, get_time_control_stats, get_dashboard_summary,
    clear_database, cache_exists, get_cache_stats, get_cached_games,
    get_cached_game_pgn, get_cached_game_by_id, get_cached_elo_distribution,
    get_cached_openings, get_random_cached_game
)

# --- CONFIGURATION ---
app = Flask(__name__, template_folder='templates', static_folder='static')
app.config['SECRET_KEY'] = 'chess-analytics-secret-key'

STOCKFISH_PATH = "/usr/bin/stockfish"
# Glob pattern to find Lichess database on USB
LICHESS_DB_PATTERN = "/run/*/*/*/lichess*.pgn.zst"
PGN_DATA_DIR = "pgn_data"

# Default limits (increased for more comprehensive analysis)
DEFAULT_EXTRACT_COUNT = 50
DEFAULT_ANALYZE_COUNT = 100


def find_lichess_database():
    """Find the Lichess database using glob pattern."""
    matches = glob.glob(LICHESS_DB_PATTERN)
    return matches[0] if matches else None

# Initialize database
init_database()


# ============================================================
# API ROUTES
# ============================================================

@app.route('/api/dashboard')
def api_dashboard():
    """Get dashboard summary data."""
    summary = get_dashboard_summary()
    aggregate = get_aggregate_stats()
    elo_dist = get_elo_distribution()
    
    # Include cache stats
    cache_info = get_cache_stats()
    
    return jsonify({
        'summary': summary,
        'aggregate': aggregate,
        'elo_distribution': elo_dist,
        'cache': cache_info
    })


@app.route('/api/elo-comparison')
def api_elo_comparison():
    """Get ELO bracket comparison data."""
    data = get_elo_comparison_data()
    return jsonify(data)


@app.route('/api/openings')
def api_openings():
    """Get opening statistics."""
    limit = request.args.get('limit', 20, type=int)
    data = get_opening_stats(limit)
    return jsonify(data)


@app.route('/api/time-controls')
def api_time_controls():
    """Get time control statistics."""
    data = get_time_control_stats()
    return jsonify(data)


@app.route('/api/games')
def api_games():
    """Get games with filtering."""
    limit = request.args.get('limit', 50, type=int)
    offset = request.args.get('offset', 0, type=int)
    elo_min = request.args.get('elo_min', type=int)
    elo_max = request.args.get('elo_max', type=int)
    opening = request.args.get('opening')
    eco = request.args.get('eco')
    
    games = get_all_games(limit, offset, elo_min, elo_max, opening, eco)
    
    # Remove moves_json from list view for performance
    for g in games:
        g.pop('moves_json', None)
    
    return jsonify(games)


@app.route('/api/game/<game_id>')
def api_game_detail(game_id):
    """Get detailed game analysis."""
    game = get_game_by_id(game_id)
    if game:
        return jsonify(game)
    return jsonify({'error': 'Game not found'}), 404


@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    """Analyze games from a PGN file or text."""
    data = request.json
    
    if 'pgn_text' in data:
        # Analyze provided PGN text
        pgn_text = data['pgn_text']
        analyzer = ChessAnalyzer()
        result = analyzer.analyze_game(pgn_text)
        analyzer.close()
        
        if result:
            save_game_analysis(result)
            return jsonify(result.to_dict())
        return jsonify({'error': 'Failed to analyze game'}), 400
    
    elif 'file' in data:
        # Analyze from file
        filepath = data['file']
        max_games = data.get('max_games', DEFAULT_ANALYZE_COUNT)
        
        if not os.path.exists(filepath):
            return jsonify({'error': f'File not found: {filepath}'}), 404
        
        analyzer = ChessAnalyzer()
        results = analyzer.analyze_pgn_file(filepath, max_games)
        analyzer.close()
        
        # Save to database
        saved = 0
        for r in results:
            if save_game_analysis(r):
                saved += 1
        
        return jsonify({
            'analyzed': len(results),
            'saved': saved
        })
    
    return jsonify({'error': 'Provide pgn_text or file'}), 400


@app.route('/api/analyze-lichess-url', methods=['POST'])
def api_analyze_lichess_url():
    """Analyze a game from Lichess URL."""
    import requests
    
    data = request.json
    url = data.get('url', '')
    
    # Extract game ID
    match = re.search(r'lichess\.org/([a-zA-Z0-9]{8})', url)
    if not match:
        return jsonify({'error': 'Invalid Lichess URL'}), 400
    
    game_id = match.group(1)
    
    # Check if already analyzed
    existing = get_game_by_id(game_id)
    if existing:
        return jsonify(existing)
    
    # Download PGN
    pgn_url = f"https://lichess.org/game/export/{game_id}?evals=0&clocks=1"
    try:
        resp = requests.get(pgn_url, headers={'Accept': 'application/x-chess-pgn'})
        if resp.status_code != 200:
            return jsonify({'error': 'Failed to fetch game from Lichess'}), 400
        
        pgn_text = resp.text
    except Exception as e:
        return jsonify({'error': str(e)}), 400
    
    # Analyze
    analyzer = ChessAnalyzer()
    result = analyzer.analyze_game(pgn_text)
    analyzer.close()
    
    if result:
        save_game_analysis(result)
        return jsonify(result.to_dict())
    
    return jsonify({'error': 'Failed to analyze game'}), 400


@app.route('/api/extract-from-db', methods=['POST'])
def api_extract_from_db():
    """Extract games from Lichess database."""
    data = request.json
    elo_min = data.get('elo_min', 1000)
    elo_max = data.get('elo_max', 1400)
    count = data.get('count', DEFAULT_EXTRACT_COUNT)
    
    # Find database using glob pattern
    db_path = find_lichess_database()
    if not db_path:
        return jsonify({'error': 'Lichess database not found. Mount the USB drive and ensure path matches: ' + LICHESS_DB_PATTERN}), 404
    
    # Use the loader to extract games
    output_file = f"lichess_{elo_min}_{elo_max}.pgn"
    output_path = os.path.join(PGN_DATA_DIR, output_file)
    
    try:
        # Run extraction
        cmd = [
            'python', 'lichess_db_loader.py',
            '--elo-min', str(elo_min),
            '--elo-max', str(elo_max),
            '--count', str(count),
            '--output', output_file
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        
        if result.returncode == 0 and os.path.exists(output_path):
            return jsonify({
                'success': True,
                'file': output_path,
                'message': f'Extracted {count} games to {output_file}'
            })
        else:
            return jsonify({'error': result.stderr or 'Extraction failed'}), 500
            
    except subprocess.TimeoutExpired:
        return jsonify({'error': 'Extraction timed out'}), 500
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/batch-analyze', methods=['POST'])
def api_batch_analyze():
    """Batch analyze extracted games and save to database."""
    data = request.json
    filepath = data.get('file')
    max_games = data.get('max_games', DEFAULT_ANALYZE_COUNT)
    
    if not filepath or not os.path.exists(filepath):
        return jsonify({'error': 'File not found'}), 404
    
    analyzer = ChessAnalyzer()
    results = []
    saved = 0
    
    def progress_callback(current, total):
        pass  # Could implement SSE for real-time progress
    
    try:
        results = analyzer.analyze_pgn_file(filepath, max_games, progress_callback)
        
        for r in results:
            if save_game_analysis(r):
                saved += 1
                
    finally:
        analyzer.close()
    
    return jsonify({
        'analyzed': len(results),
        'saved': saved,
        'games': [r.to_dict() for r in results[:5]]  # Return first 5 as preview
    })


@app.route('/api/insights')
def api_insights():
    """Generate analytical insights from the data."""
    elo_data = get_elo_comparison_data()
    opening_data = get_opening_stats(10)
    aggregate = get_aggregate_stats()
    
    insights = []
    
    # ELO-based insights
    if len(elo_data) >= 2:
        # Compare beginner vs advanced
        beginners = [d for d in elo_data if d['elo_min'] < 1200]
        advanced = [d for d in elo_data if d['elo_min'] >= 1600]
        
        if beginners and advanced:
            beg_acpl = sum(d.get('avg_acpl', 0) or 0 for d in beginners) / len(beginners)
            adv_acpl = sum(d.get('avg_acpl', 0) or 0 for d in advanced) / len(advanced)
            
            if beg_acpl > 0 and adv_acpl > 0:
                improvement = ((beg_acpl - adv_acpl) / beg_acpl) * 100
                insights.append({
                    'category': 'ELO Analysis',
                    'title': 'Skill Gap Analysis',
                    'description': f'Advanced players (1600+) have {improvement:.1f}% lower average centipawn loss than beginners (<1200). This translates to approximately {(beg_acpl - adv_acpl):.0f} fewer centipawns lost per move.',
                    'metric': f'{improvement:.1f}%',
                    'type': 'comparison'
                })
        
        # Phase-specific insights
        for d in elo_data:
            if d.get('games_count', 0) > 3:
                opening = d.get('opening_acpl') or 0
                middlegame = d.get('middlegame_acpl') or 0
                endgame = d.get('endgame_acpl') or 0
                
                if opening > 0 and middlegame > 0 and endgame > 0:
                    worst_phase = max([('Opening', opening), ('Middlegame', middlegame), ('Endgame', endgame)], key=lambda x: x[1])
                    insights.append({
                        'category': f"{d['label']} ({d['elo_range']})",
                        'title': f'Weakest Phase: {worst_phase[0]}',
                        'description': f"Players in the {d['elo_range']} ELO range struggle most in the {worst_phase[0].lower()} with ACPL of {worst_phase[1]:.1f}.",
                        'metric': f'{worst_phase[1]:.1f}',
                        'type': 'weakness'
                    })
                    break  # Just one example
    
    # Opening insights
    if opening_data:
        most_popular = opening_data[0]
        insights.append({
            'category': 'Opening Analysis',
            'title': f"Most Popular: {most_popular['opening'][:30]}...",
            'description': f"Played in {most_popular['games_count']} games with average accuracy of {most_popular.get('avg_accuracy', 0):.1f}%. White wins {most_popular.get('white_win_rate', 0):.1f}% of games.",
            'metric': f"{most_popular['games_count']} games",
            'type': 'popular'
        })
    
    # Blunder analysis
    if aggregate.get('avg_blunders_per_game'):
        avg_blunders = aggregate['avg_blunders_per_game']
        insights.append({
            'category': 'Error Analysis',
            'title': 'Average Blunders Per Game',
            'description': f'Across all analyzed games, players average {avg_blunders:.1f} blunders per game. Reducing blunders by 50% could improve win rate significantly.',
            'metric': f'{avg_blunders:.1f}',
            'type': 'metric'
        })
    
    return jsonify(insights)


@app.route('/api/export/csv')
def api_export_csv():
    """Export analysis data as CSV."""
    import csv
    from io import StringIO
    
    games = get_all_games(limit=1000)
    
    output = StringIO()
    writer = csv.writer(output)
    
    # Header
    writer.writerow([
        'Game ID', 'Date', 'White', 'White ELO', 'Black', 'Black ELO',
        'Opening', 'ECO', 'Result', 'Time Control',
        'White ACPL', 'White Accuracy', 'White Blunders', 'White Mistakes',
        'Black ACPL', 'Black Accuracy', 'Black Blunders', 'Black Mistakes'
    ])
    
    for g in games:
        writer.writerow([
            g.get('game_id'), g.get('date'), g.get('white_name'), g.get('white_elo'),
            g.get('black_name'), g.get('black_elo'), g.get('opening'), g.get('eco'),
            g.get('result'), g.get('time_control'),
            round(g.get('white_acpl', 0) or 0, 1), round(g.get('white_accuracy', 0) or 0, 1),
            g.get('white_blunders'), g.get('white_mistakes'),
            round(g.get('black_acpl', 0) or 0, 1), round(g.get('black_accuracy', 0) or 0, 1),
            g.get('black_blunders'), g.get('black_mistakes')
        ])
    
    output.seek(0)
    
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'chess_analysis_{datetime.now().strftime("%Y%m%d")}.csv'
    )


@app.route('/api/clear-database', methods=['POST'])
def api_clear_database():
    """Clear all data from database."""
    clear_database()
    return jsonify({'success': True, 'message': 'Database cleared'})


# ============================================================
# CACHE API ROUTES (Fast access to preloaded games)
# ============================================================

@app.route('/api/cache/status')
def api_cache_status():
    """Get cache status and statistics."""
    return jsonify(get_cache_stats())


@app.route('/api/cache/games')
def api_cache_games():
    """Get games from preloaded cache (fast)."""
    limit = request.args.get('limit', 100, type=int)
    offset = request.args.get('offset', 0, type=int)
    elo_min = request.args.get('elo_min', type=int)
    elo_max = request.args.get('elo_max', type=int)
    opening = request.args.get('opening')
    eco = request.args.get('eco')
    bracket = request.args.get('bracket')
    
    games = get_cached_games(limit, offset, elo_min, elo_max, opening, eco, bracket)
    
    # Remove pgn_text for list view performance
    for g in games:
        g.pop('pgn_text', None)
    
    return jsonify({
        'count': len(games),
        'games': games
    })


@app.route('/api/cache/game/<game_id>')
def api_cache_game(game_id):
    """Get a specific game from cache."""
    game = get_cached_game_by_id(game_id)
    if game:
        return jsonify(game)
    return jsonify({'error': 'Game not found in cache'}), 404


@app.route('/api/cache/game/<game_id>/pgn')
def api_cache_game_pgn(game_id):
    """Get raw PGN text for a game from cache."""
    pgn = get_cached_game_pgn(game_id)
    if pgn:
        return pgn, 200, {'Content-Type': 'text/plain'}
    return jsonify({'error': 'Game not found in cache'}), 404


@app.route('/api/cache/random')
def api_cache_random():
    """Get a random game from cache."""
    elo_min = request.args.get('elo_min', type=int)
    elo_max = request.args.get('elo_max', type=int)
    
    game = get_random_cached_game(elo_min, elo_max)
    if game:
        return jsonify(game)
    return jsonify({'error': 'No games in cache'}), 404


@app.route('/api/cache/elo-distribution')
def api_cache_elo_distribution():
    """Get ELO distribution from cache."""
    return jsonify(get_cached_elo_distribution())


@app.route('/api/cache/openings')
def api_cache_openings():
    """Get opening statistics from cache."""
    limit = request.args.get('limit', 20, type=int)
    return jsonify(get_cached_openings(limit))


@app.route('/api/cache/analyze/<game_id>', methods=['POST'])
def api_cache_analyze_game(game_id):
    """Analyze a game from cache using Stockfish."""
    pgn = get_cached_game_pgn(game_id)
    if not pgn:
        return jsonify({'error': 'Game not found in cache'}), 404
    
    # Check if already analyzed
    existing = get_game_by_id(game_id)
    if existing:
        return jsonify(existing)
    
    # Analyze with Stockfish
    analyzer = ChessAnalyzer()
    result = analyzer.analyze_game(pgn)
    analyzer.close()
    
    if result:
        save_game_analysis(result)
        return jsonify(result.to_dict())
    
    return jsonify({'error': 'Failed to analyze game'}), 400


@app.route('/api/cache/batch-analyze', methods=['POST'])
def api_cache_batch_analyze():
    """Batch analyze games from cache."""
    data = request.json
    elo_min = data.get('elo_min')
    elo_max = data.get('elo_max')
    bracket = data.get('bracket')
    max_games = data.get('max_games', 50)
    
    # Get games from cache
    games = get_cached_games(max_games, 0, elo_min, elo_max, bracket=bracket)
    
    if not games:
        return jsonify({'error': 'No games found matching criteria'}), 404
    
    analyzer = ChessAnalyzer()
    analyzed = 0
    saved = 0
    
    try:
        for game in games:
            pgn = get_cached_game_pgn(game['game_id'])
            if pgn:
                # Check if already analyzed
                existing = get_game_by_id(game['game_id'])
                if existing:
                    analyzed += 1
                    saved += 1
                    continue
                
                result = analyzer.analyze_game(pgn)
                if result:
                    analyzed += 1
                    if save_game_analysis(result):
                        saved += 1
    finally:
        analyzer.close()
    
    return jsonify({
        'requested': len(games),
        'analyzed': analyzed,
        'saved': saved
    })


# ============================================================
# PAGE ROUTES
# ============================================================

@app.route('/')
def index():
    """Main dashboard page."""
    return render_template('dashboard.html')


@app.route('/games')
def games_page():
    """Games browser page."""
    return render_template('games.html')


@app.route('/game/<game_id>')
def game_detail_page(game_id):
    """Individual game review page."""
    return render_template('game_review.html', game_id=game_id)


@app.route('/compare')
def compare_page():
    """ELO comparison page."""
    return render_template('compare.html')


@app.route('/analyze')
def analyze_page():
    """Analysis page for uploading/analyzing games."""
    return render_template('analyze.html')


@app.route('/insights')
def insights_page():
    """Insights and reports page."""
    return render_template('insights.html')


# ============================================================
# MAIN
# ============================================================

if __name__ == '__main__':
    # Ensure directories exist
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    os.makedirs(PGN_DATA_DIR, exist_ok=True)
    
    print("\n" + "=" * 50)
    print("  Chess Business Analytics")
    print("  http://localhost:5000")
    print("=" * 50 + "\n")
    
    app.run(debug=True, port=5000)
