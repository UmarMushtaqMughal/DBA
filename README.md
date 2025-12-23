# Chess Business Analytics 🎯

A comprehensive chess game analysis platform built with Python/Flask. Analyzes games from the Lichess database using Stockfish engine to provide insights across different ELO brackets.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Flask](https://img.shields.io/badge/Flask-3.0+-green)
![Stockfish](https://img.shields.io/badge/Stockfish-16+-orange)

## Features

### 📊 Analytics Dashboard
- Real-time statistics across all analyzed games
- ELO distribution charts
- ACPL (Average Centipawn Loss) comparison by skill level
- Popular openings analysis

### 🎮 Game Browser
- Filter games by ELO range, opening, ECO code
- View preloaded cache (50,000+ games) or analyzed games
- Random game selection for quick analysis

### 🔍 Deep Analysis
- Move-by-move Stockfish evaluation
- Blunder, mistake, and inaccuracy detection
- Phase-specific analysis (opening, middlegame, endgame)
- Interactive chessboard with evaluation bar

### 📈 Insights
- Skill gap analysis between ELO brackets
- Weakest phase identification per skill level
- Opening performance statistics

## Prerequisites

- **Python 3.10+**
- **Stockfish** chess engine
- **Lichess Database** (optional, for bulk loading)

### Install Stockfish

```bash
# Arch Linux
sudo pacman -S stockfish

# Ubuntu/Debian
sudo apt install stockfish

# macOS
brew install stockfish
```

## Installation

1. **Clone the repository**
```bash
git clone https://github.com/YOUR_USERNAME/chess-business-analytics.git
cd chess-business-analytics
```

2. **Create virtual environment**
```bash
python -m venv chess_env
source chess_env/bin/activate  # Linux/macOS
# or: chess_env\Scripts\activate  # Windows
```

3. **Install dependencies**
```bash
pip install flask python-chess requests pandas
```

4. **Run the application**
```bash
python app.py
```

5. **Open in browser**
```
http://localhost:5000
```

## Loading Games

### Option 1: From Lichess URL
1. Go to the Analyze page
2. Paste any Lichess game URL
3. Click "Analyze"

### Option 2: Bulk Load from Lichess Database
If you have a Lichess monthly database (`.pgn.zst` file):

```bash
# Preload 10,000 games distributed across ELO brackets
python preload_games.py --count 10000

# Check cache status
python preload_games.py --status
```

### Option 3: Extract Specific ELO Range
```bash
# Extract 50 games from 1400-1600 ELO
python lichess_db_loader.py --elo-min 1400 --elo-max 1600 --count 50
```

## Project Structure

```
chess-business-analytics/
├── app.py                 # Main Flask application
├── analysis_engine.py     # Stockfish analysis engine
├── database.py            # SQLite database management
├── preload_games.py       # Bulk game loader from Lichess DB
├── lichess_db_loader.py   # Extract games by ELO from .zst
├── templates/
│   ├── dashboard.html     # Main dashboard
│   ├── games.html         # Game browser
│   ├── game_review.html   # Individual game analysis
│   ├── compare.html       # ELO comparison page
│   ├── analyze.html       # Import/analyze page
│   └── insights.html      # Analytical insights
├── static/                # Static assets
└── pgn_data/             # Extracted PGN files
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/dashboard` | GET | Dashboard summary data |
| `/api/games` | GET | List analyzed games with filters |
| `/api/game/<id>` | GET | Detailed game analysis |
| `/api/elo-comparison` | GET | ELO bracket statistics |
| `/api/cache/status` | GET | Preloaded cache info |
| `/api/cache/games` | GET | Browse cached games |
| `/api/cache/analyze/<id>` | POST | Analyze cached game |
| `/api/export/csv` | GET | Export data as CSV |

## Configuration

Edit `app.py` or `analysis_engine.py` to change:

```python
STOCKFISH_PATH = "/usr/bin/stockfish"  # Path to Stockfish
ANALYSIS_DEPTH = 0.1  # Seconds per move for analysis
```

## Screenshots

### Dashboard
- Total games analyzed
- Average accuracy and ACPL
- ELO distribution chart

### Game Review
- Interactive chessboard
- Move-by-move evaluation
- Player accuracy comparison

### Insights
- Skill gap analysis
- Phase weakness detection

## License

MIT License - feel free to use for your projects!

## Acknowledgments

- [Lichess](https://lichess.org) for the game database
- [Stockfish](https://stockfishchess.org) for the analysis engine
- [python-chess](https://python-chess.readthedocs.io/) for PGN parsing
- [chessboard.js](https://chessboardjs.com/) for the UI board
