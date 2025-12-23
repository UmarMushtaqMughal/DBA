import chess
import chess.pgn
import chess.engine
import subprocess
import os
import re

# --- CONFIGURATION ---
STOCKFISH_PATH = "/usr/bin/stockfish"
PGN_FILE = "pgn_data/beginner.pgn" 
OUTPUT_HTML = "my_game_review.html"
BLUNDER_THRESHOLD = 150  # 1.5 pawns value

def get_ai_explanation(fen, move, score_drop):
    """
    Uses TGPT to explain the blunder.
    Includes simple cleaning to remove 'Loading' bars from output.
    """
    prompt = (
        f"I am a chess coach. The board FEN is: {fen}. "
        f"The move played was {move}, resulting in a loss of {score_drop/100:.1f} points. "
        "Briefly explain why this move was a mistake. Keep it short (2 sentences)."
    )
    
    try:
        # Run tgpt
        process = subprocess.Popen(
            ['tgpt', prompt], 
            stdout=subprocess.PIPE, 
            stderr=subprocess.PIPE,
            text=True
        )
        stdout, _ = process.communicate()
        
        # Clean up "Loading" artifacts if tgpt prints them
        clean_text = re.sub(r':: Loading ::|@web_search|\[.*?\]', '', stdout)
        return clean_text.strip()
    except Exception as e:
        return f"AI Error: {e}"

def generate_html_report(game_data):
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Arch Linux Chess Review</title>
        <link rel="stylesheet" href="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.css">
        <script src="https://code.jquery.com/jquery-3.5.1.min.js"></script>
        <script src="https://unpkg.com/@chrisoakman/chessboardjs@1.0.0/dist/chessboard-1.0.0.min.js"></script>
        <script src="https://cdnjs.cloudflare.com/ajax/libs/chess.js/0.10.2/chess.js"></script>
        
        <style>
            body {{ font-family: 'Segoe UI', sans-serif; background-color: #1e1e1e; color: #d4d4d4; display: flex; padding: 20px; }}
            #board {{ width: 500px; margin-right: 20px; }}
            #sidebar {{ width: 400px; height: 500px; overflow-y: auto; background: #252526; padding: 10px; border-radius: 5px; }}
            .move-box {{ padding: 10px; border-bottom: 1px solid #333; cursor: pointer; }}
            .move-box:hover {{ background: #333; }}
            .blunder {{ border-left: 4px solid #f44336; background: #2d1b1b; }}
            .annotation {{ color: #aaa; font-style: italic; margin-top: 5px; font-size: 0.9em; }}
            .eval {{ font-weight: bold; color: #fff; }}
        </style>
    </head>
    <body>
        <div id="board"></div>
        <div id="sidebar">
            <h2>Game Analysis</h2>
            <div id="moves-list">
                {game_data}
            </div>
        </div>

        <script>
            // --- FIX: Explicitly point to the Wikipedia Piece Images ---
            var config = {{
                position: 'start',
                draggable: true,
                pieceTheme: 'https://chessboardjs.com/img/chesspieces/wikipedia/{{piece}}.png'
            }};
            
            var board = Chessboard('board', config);
            
            // Function to jump to a specific FEN
            window.showPosition = function(fen) {{
                board.position(fen);
            }}
        </script>
    </body>
    </html>
    """
    with open(OUTPUT_HTML, "w") as f:
        f.write(html_content)
    print(f"\n[+] Report Generated: {os.path.abspath(OUTPUT_HTML)}")

def analyze_game():
    print("[-] Loading Engine...")
    try:
        engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
    except Exception as e:
        print(f"Error loading Stockfish: {e}")
        return

    # Check if file exists
    if not os.path.exists(PGN_FILE):
        print(f"Error: {PGN_FILE} not found. Did you run the downloader?")
        return

    with open(PGN_FILE) as f:
        try:
            game = chess.pgn.read_game(f)
        except:
            print("Error reading PGN.")
            return

    board = game.board()
    html_moves = ""
    move_num = 1
    
    print("[-] Analyzing game...")
    
    for move in game.mainline_moves():
        # Score Before
        info_pre = engine.analyse(board, chess.engine.Limit(time=0.1))
        score_pre = info_pre["score"].white().score(mate_score=1000)

        san_move = board.san(move)
        board.push(move)
        fen = board.fen()

        # Score After
        info_post = engine.analyse(board, chess.engine.Limit(time=0.1))
        score_post = info_post["score"].white().score(mate_score=1000)

        # Calculate Blunder
        diff = abs(score_pre - score_post)
        
        css_class = "move-box"
        annotation = ""
        
        if diff > BLUNDER_THRESHOLD:
            css_class += " blunder"
            print(f"    > Blunder: {san_move} (Drop: {diff})")
            # Only ask AI if it's a blunder to save time
            explanation = get_ai_explanation(fen, san_move, diff)
            annotation = f"<div class='annotation'><b>COACH:</b> {explanation}</div>"
        
        html_moves += f"""
        <div class="{css_class}" onclick="showPosition('{fen}')">
            <span class="eval">cp: {score_post}</span> 
            <strong>{san_move}</strong>
            {annotation}
        </div>
        """

    engine.quit()
    generate_html_report(html_moves)

if __name__ == "__main__":
    analyze_game()
