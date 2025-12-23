import chess
import chess.pgn
import chess.engine
import requests
import subprocess
import io
import re
from flask import Flask, render_template_string, request, jsonify

# --- CONFIGURATION ---
app = Flask(__name__)
STOCKFISH_PATH = "/usr/bin/stockfish"
HEADERS = {"User-Agent": "ArchLinuxChessApp/1.0"}

# HTML TEMPLATE
HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Arch Chess Coach</title>
    <link rel="stylesheet" href="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.css">
    <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
    <style>
        :root { --bg: #0f0f12; --panel: #1e1e24; --accent: #61dafb; --red: #ff5f5f; --green: #4caf50; }
        body { font-family: 'Inter', sans-serif; background: var(--bg); color: #e0e0e0; margin: 0; display: flex; height: 100vh; overflow: hidden; }
        
        #container { display: flex; width: 100%; max-width: 1400px; margin: 0 auto; padding: 20px; gap: 20px; }
        #left-panel { flex: 0 0 500px; display: flex; flex-direction: column; gap: 20px; }
        #right-panel { flex: 1; background: var(--panel); border-radius: 12px; display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 10px 30px rgba(0,0,0,0.3); }

        /* Controls Section */
        .controls { background: var(--panel); padding: 15px; border-radius: 12px; display: flex; flex-direction: column; gap: 15px; }
        
        .control-row { display: flex; gap: 10px; }
        
        input, select, button { padding: 10px 15px; border-radius: 6px; border: none; font-family: inherit; font-weight: 600; }
        input { background: #2a2a35; color: white; border: 1px solid #333; flex-grow: 1; }
        select { background: #2a2a35; color: white; border: 1px solid #333; }
        
        button { cursor: pointer; transition: opacity 0.2s; }
        button.primary { background: var(--accent); color: #000; flex-grow: 1; }
        button.secondary { background: #333; color: white; }
        button:hover { opacity: 0.9; }
        button:disabled { opacity: 0.5; cursor: wait; }

        .divider { border-top: 1px solid #333; margin: 5px 0; }

        /* Board */
        #board { width: 100%; }
        
        /* Analysis Feed */
        #header { padding: 15px; border-bottom: 1px solid #333; font-weight: bold; font-size: 1.1em; display: flex; justify-content: space-between; }
        #moves-list { flex: 1; overflow-y: auto; padding: 0; }
        
        .move-row { display: flex; padding: 12px 15px; border-bottom: 1px solid #2a2a35; cursor: pointer; transition: background 0.1s; align-items: flex-start; }
        .move-row:hover { background: #2a2a35; }
        .move-row.active { background: #323240; border-left: 4px solid var(--accent); }
        .move-row.blunder { border-left: 4px solid var(--red); background: rgba(255, 95, 95, 0.05); }
        
        .move-num { width: 30px; color: #666; font-family: 'JetBrains Mono'; font-size: 0.9em; margin-top: 2px; }
        .move-san { width: 60px; font-weight: bold; font-size: 1.1em; }
        .move-eval { width: 80px; font-family: 'JetBrains Mono'; color: #aaa; font-size: 0.9em; margin-top: 2px; }
        
        .coach-box { flex: 1; margin-left: 10px; }
        .coach-btn { background: var(--panel); border: 1px solid var(--red); color: var(--red); font-size: 0.8em; padding: 5px 10px; }
        .coach-btn:hover { background: var(--red); color: white; }
        .coach-text { margin-top: 8px; font-size: 0.9em; color: #ddd; line-height: 1.4; background: #251818; padding: 8px; border-radius: 4px; display: none; }
        .loading-text { color: #888; font-style: italic; font-size: 0.8em; display: none; }

        #status { color: #888; font-size: 0.9em; margin-top: 10px; text-align: center; height: 20px; }
    </style>
</head>
<body>

<div id="container">
    <div id="left-panel">
        <div class="controls">
            <div class="control-row">
                <select id="elo-select">
                    <option value="600">Beginner (600 Elo)</option>
                    <option value="1600">Intermediate (1600 Elo)</option>
                    <option value="2200">Master (2200 Elo)</option>
                </select>
                <button class="primary" id="rand-btn" onclick="loadRandomGame()">Find Random Game</button>
            </div>
            
            <div class="divider"></div>
            
            <div class="control-row">
                <input type="text" id="link-input" placeholder="Paste Lichess Link (e.g. lichess.org/AbCdEfGh)">
                <button class="secondary" id="link-btn" onclick="analyzeLink()">Analyze Link</button>
            </div>
        </div>
        
        <div id="board"></div>
        <div id="status">Ready</div>
    </div>

    <div id="right-panel">
        <div id="header">
            <span>Game Analysis</span>
            <span id="game-info" style="color:#666; font-size:0.8em"></span>
        </div>
        <div id="moves-list">
            <div style="padding: 20px; text-align: center; color: #666;">
                Select a game mode to start analysis.
            </div>
        </div>
    </div>
</div>

<script src="https://code.jquery.com/jquery-3.5.1.min.js"></script>
<script src="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/chess.js/0.10.2/chess.js"></script>

<script>
    var board = Chessboard('board', {
        position: 'start',
        draggable: false, 
        pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{piece}.png'
    });

    // --- MODE 1: Random Game ---
    function loadRandomGame() {
        var elo = $('#elo-select').val();
        setLoadingState(true);
        
        $.post('/get_game', { elo: elo }, function(data) {
            handleResponse(data);
        }).fail(function() {
            alert("Network Error");
            setLoadingState(false);
        });
    }

    // --- MODE 2: Direct Link ---
    function analyzeLink() {
        var url = $('#link-input').val();
        if (!url) { alert("Please paste a link first!"); return; }
        
        setLoadingState(true);
        
        $.post('/analyze_url', { url: url }, function(data) {
            handleResponse(data);
        }).fail(function() {
            alert("Network Error. Is the link valid?");
            setLoadingState(false);
        });
    }

    function handleResponse(data) {
        if (data.error) {
            alert(data.error);
            setLoadingState(false);
            return;
        }
        renderMoves(data);
        board.position('start');
        $('#status').text('Analysis Complete.');
        $('#game-info').text(data.white + ' vs ' + data.black);
        setLoadingState(false);
    }

    function setLoadingState(isLoading) {
        if (isLoading) {
            $('button').prop('disabled', true);
            $('#status').text('Downloading & Analyzing... (Please Wait)');
            $('#moves-list').html('<div style="padding:20px; text-align:center;">Running Stockfish Analysis...<br>This usually takes 5-10 seconds.</div>');
        } else {
            $('button').prop('disabled', false);
        }
    }

    function renderMoves(data) {
        var html = '';
        data.moves.forEach(function(move, index) {
            var blunderClass = move.is_blunder ? 'blunder' : '';
            var evalColor = move.eval.startsWith('-') ? '#ff5f5f' : '#4caf50';
            
            var coachHtml = '';
            if (move.is_blunder) {
                coachHtml = `
                    <div class="coach-box">
                        <button class="coach-btn" onclick="askCoach('${move.fen}', '${move.san}', ${move.eval_loss}, this)">Why is this bad?</button>
                        <span class="loading-text">Coach is thinking...</span>
                        <div class="coach-text"></div>
                    </div>`;
            } else {
                coachHtml = '<div class="coach-box"></div>';
            }

            html += `
            <div class="move-row ${blunderClass}" onclick="showMove('${move.fen}', this)">
                <div class="move-num">${Math.floor(index/2) + 1}.</div>
                <div class="move-san">${move.san}</div>
                <div class="move-eval" style="color:${evalColor}">${move.eval}</div>
                ${coachHtml}
            </div>`;
        });
        $('#moves-list').html(html);
    }

    window.showMove = function(fen, element) {
        board.position(fen);
        $('.move-row').removeClass('active');
        $(element).addClass('active');
    };

    window.askCoach = function(fen, move, loss, btn) {
        event.stopPropagation();
        var container = $(btn).parent();
        var loading = container.find('.loading-text');
        var output = container.find('.coach-text');

        $(btn).hide();
        loading.show();

        $.post('/ask_coach', { fen: fen, move: move, loss: loss }, function(data) {
            loading.hide();
            output.text(data.explanation).fadeIn();
        });
    };
    
    $(window).resize(board.resize);
</script>
</body>
</html>
"""

# --- BACKEND LOGIC ---

@app.route('/')
def home():
    return render_template_string(HTML_TEMPLATE)

# --- MODE 1: Get Random Game ---
@app.route('/get_game', methods=['POST'])
def get_game():
    elo = request.form.get('elo')
    explorer_url = "https://explorer.lichess.ovh/lichess"
    params = {
        "variant": "standard", "speeds": "blitz,rapid",
        "ratings": [int(elo)], "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "recentGames": 1
    }
    try:
        resp = requests.get(explorer_url, params=params, headers=HEADERS)
        data = resp.json()
        if not data.get('recentGames'): return jsonify({'error': 'No games found.'})
        
        game = data['recentGames'][0]
        return process_game_id(game['id'], game['white']['name'], game['black']['name'])
    except Exception as e:
        return jsonify({'error': str(e)})

# --- MODE 2: Analyze Specific Link ---
@app.route('/analyze_url', methods=['POST'])
def analyze_url():
    url = request.form.get('url')
    
    # Extract Game ID using Regex (supports standard and short links)
    # Matches: lichess.org/AbCdEfGh or lichess.org/AbCdEfGh/black
    match = re.search(r'lichess\.org/([a-zA-Z0-9]{8})', url)
    
    if not match:
        return jsonify({'error': 'Invalid Lichess URL. It should look like: https://lichess.org/AbCdEfGh'})
    
    game_id = match.group(1)
    
    # We don't know player names yet, so we pass placeholders
    # The analysis function could parse them from PGN headers if we wanted to be fancy
    return process_game_id(game_id, "White", "Black")

def process_game_id(game_id, white, black):
    # Fetch PGN
    pgn_url = f"https://lichess.org/game/export/{game_id}?evals=0&clocks=0"
    try:
        pgn_text = requests.get(pgn_url, headers=HEADERS).text
        return analyze_pgn_string(pgn_text, white, black)
    except Exception as e:
        return jsonify({'error': f"Failed to download game: {e}"})

def analyze_pgn_string(pgn_text, white, black):
    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)
    
    # Update names from PGN headers if available
    if game.headers.get("White"): white = game.headers["White"]
    if game.headers.get("Black"): black = game.headers["Black"]
    
    board = game.board()
    analyzed_moves = []
    limit = 0
    
    for move in game.mainline_moves():
        if limit > 80: break # Increased limit to 40 moves
        
        info_pre = engine.analyse(board, chess.engine.Limit(time=0.05))
        score_pre = info_pre["score"].white().score(mate_score=1000)
        
        san = board.san(move)
        board.push(move)
        
        info_post = engine.analyse(board, chess.engine.Limit(time=0.05))
        score_post = info_post["score"].white().score(mate_score=1000)
        
        diff = abs(score_pre - score_post)
        is_blunder = diff > 150 
        
        eval_display = f"{score_post/100:.1f}"
        if score_post > 0: eval_display = f"+{eval_display}"
        
        analyzed_moves.append({
            "san": san, "fen": board.fen(), "eval": eval_display,
            "eval_loss": diff, "is_blunder": is_blunder
        })
        limit += 1
        
    engine.quit()
    return jsonify({
        "white": white, "black": black, "moves": analyzed_moves
    })

@app.route('/ask_coach', methods=['POST'])
def ask_coach():
    fen = request.form.get('fen')
    move = request.form.get('move')
    loss = request.form.get('loss')
    
    prompt = (
        f"I am a beginner chess player. Position: {fen}. "
        f"I played {move} (Blunder, -{float(loss)/100:.1f} points). "
        "Explain simply why this is bad in 30 words. No Markdown."
    )
    
    try:
        process = subprocess.Popen(
            ['tgpt', prompt], 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True
        )
        stdout, _ = process.communicate()
        
        # Cleaner logic
        clean_text = re.sub(r'[⣾⣽⣻⢿⡿⣟⣯⣷]+\s*Loading\s*', '', stdout)
        clean_text = re.sub(r':: Loading ::|@web_search|\[.*?\]', '', clean_text).strip()
        
        return jsonify({'explanation': clean_text})
        
    except Exception as e:
        return jsonify({'explanation': "Coach is currently offline."})

if __name__ == "__main__":
    app.run(debug=True, port=5000)
