import chess.pgn
import chess.engine
import statistics
import os

# --- CONFIGURATION ---
STOCKFISH_PATH = "/usr/bin/stockfish"
# FIXED: Filenames now match what the downloader created
FILES = ["pgn_data/beginner.pgn", "pgn_data/intermediate.pgn"]

def analyze_file(filepath):
    print(f"\n------------------------------------------------")
    print(f"Analyzing {filepath}...")
    
    if not os.path.exists(filepath):
        print(f"ERROR: File '{filepath}' not found!")
        return

    try:
        engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
    except FileNotFoundError:
        print(f"ERROR: Stockfish not found at {STOCKFISH_PATH}")
        print("Did you install it? Run: sudo pacman -S stockfish")
        return

    pgn = open(filepath)
    file_acpls = []
    games_processed = 0

    while True:
        try:
            game = chess.pgn.read_game(pgn)
        except ValueError:
            continue # Skip broken games

        if game is None: break

        games_processed += 1
        board = game.board()
        move_losses = []

        # Analyze every move
        for move in game.mainline_moves():
            # 1. Score BEFORE move
            info_pre = engine.analyse(board, chess.engine.Limit(time=0.05))
            score_pre = info_pre["score"].white().score(mate_score=1000)

            board.push(move)

            # 2. Score AFTER move
            info_post = engine.analyse(board, chess.engine.Limit(time=0.05))
            score_post = info_post["score"].white().score(mate_score=1000)

            # 3. Calculate Error (Loss)
            diff = abs(score_pre - score_post)
            
            # Filter out crazy mate scores (keep data clean)
            if diff < 2000: 
                move_losses.append(diff)

        if move_losses:
            avg_loss = statistics.mean(move_losses)
            file_acpls.append(avg_loss)
            # Print a mini-bar for visual feedback
            bar = "|" * int(avg_loss / 10) 
            print(f"  Game {games_processed}: ACPL {avg_loss:.1f} {bar}")

    engine.quit()
    
    if file_acpls:
        final_avg = statistics.mean(file_acpls)
        print(f"\nFINAL RESULT for {filepath}:")
        print(f"AVERAGE ERROR: {final_avg:.2f}")
        if final_avg > 80:
            print(">> Level: Beginner / Chaotic")
        elif final_avg < 50:
            print(">> Level: Strong / Intermediate")
    else:
        print("No valid games analyzed.")

if __name__ == "__main__":
    for f in FILES:
        analyze_file(f)
