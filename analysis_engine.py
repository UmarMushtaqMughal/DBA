"""
Chess Analysis Engine
=====================
Core analysis module using Stockfish for comprehensive game evaluation.

Metrics Calculated:
- ACPL (Average Centipawn Loss)
- Accuracy Score (lichess-style)
- Blunders, Mistakes, Inaccuracies count
- Opening/Middlegame/Endgame performance
- Move classifications
"""

import chess
import chess.pgn
import chess.engine
import statistics
import io
import re
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Tuple
from enum import Enum


# --- CONFIGURATION ---
STOCKFISH_PATH = "/usr/bin/stockfish"
ANALYSIS_TIME = 0.1  # seconds per move (increase for better accuracy)

# Move classification thresholds (in centipawns)
BRILLIANT_THRESHOLD = -50    # Found a move that's much better than expected
GREAT_THRESHOLD = 0          # Best or near-best move
GOOD_THRESHOLD = 20          # Slight inaccuracy
INACCURACY_THRESHOLD = 50    # Minor mistake
MISTAKE_THRESHOLD = 100      # Moderate mistake  
BLUNDER_THRESHOLD = 200      # Serious mistake


class MoveClass(Enum):
    BRILLIANT = "brilliant"
    GREAT = "great"
    GOOD = "good"
    BOOK = "book"
    INACCURACY = "inaccuracy"
    MISTAKE = "mistake"
    BLUNDER = "blunder"


@dataclass
class MoveAnalysis:
    """Analysis result for a single move."""
    move_number: int
    san: str
    uci: str
    fen_before: str
    fen_after: str
    player: str  # 'white' or 'black'
    eval_before: float  # centipawns
    eval_after: float
    best_move: str
    eval_loss: float
    classification: str
    is_book: bool = False
    
    def to_dict(self):
        return asdict(self)


@dataclass
class PlayerStats:
    """Statistics for one player in a game."""
    name: str
    elo: int
    color: str
    acpl: float = 0.0
    accuracy: float = 0.0
    blunders: int = 0
    mistakes: int = 0
    inaccuracies: int = 0
    great_moves: int = 0
    total_moves: int = 0
    
    def to_dict(self):
        return asdict(self)


@dataclass
class GameAnalysis:
    """Complete analysis result for a game."""
    game_id: str
    site: str
    date: str
    event: str
    opening: str
    eco: str
    time_control: str
    result: str
    termination: str
    white: PlayerStats = None
    black: PlayerStats = None
    moves: List[MoveAnalysis] = field(default_factory=list)
    opening_phase_acpl: Dict[str, float] = field(default_factory=dict)
    middlegame_phase_acpl: Dict[str, float] = field(default_factory=dict)
    endgame_phase_acpl: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self):
        result = {
            'game_id': self.game_id,
            'site': self.site,
            'date': self.date,
            'event': self.event,
            'opening': self.opening,
            'eco': self.eco,
            'time_control': self.time_control,
            'result': self.result,
            'termination': self.termination,
            'white': self.white.to_dict() if self.white else None,
            'black': self.black.to_dict() if self.black else None,
            'moves': [m.to_dict() for m in self.moves],
            'opening_phase_acpl': self.opening_phase_acpl,
            'middlegame_phase_acpl': self.middlegame_phase_acpl,
            'endgame_phase_acpl': self.endgame_phase_acpl,
        }
        return result


class ChessAnalyzer:
    """
    Main analysis engine using Stockfish.
    """
    
    def __init__(self, stockfish_path: str = STOCKFISH_PATH, analysis_time: float = ANALYSIS_TIME):
        self.stockfish_path = stockfish_path
        self.analysis_time = analysis_time
        self.engine = None
    
    def _start_engine(self):
        """Start Stockfish engine."""
        if self.engine is None:
            try:
                self.engine = chess.engine.SimpleEngine.popen_uci(self.stockfish_path)
            except FileNotFoundError:
                raise RuntimeError(f"Stockfish not found at {self.stockfish_path}")
    
    def _stop_engine(self):
        """Stop Stockfish engine."""
        if self.engine:
            self.engine.quit()
            self.engine = None
    
    def _get_score(self, info) -> float:
        """Extract centipawn score from engine info."""
        score = info["score"].white()
        if score.is_mate():
            mate_moves = score.mate()
            # Convert mate to centipawn equivalent
            if mate_moves > 0:
                return 10000 - (mate_moves * 10)
            else:
                return -10000 - (mate_moves * 10)
        return score.score()
    
    def _classify_move(self, eval_loss: float, is_book: bool = False) -> str:
        """Classify a move based on centipawn loss."""
        if is_book:
            return MoveClass.BOOK.value
        if eval_loss < BRILLIANT_THRESHOLD:
            return MoveClass.BRILLIANT.value
        elif eval_loss <= GREAT_THRESHOLD:
            return MoveClass.GREAT.value
        elif eval_loss <= GOOD_THRESHOLD:
            return MoveClass.GOOD.value
        elif eval_loss <= INACCURACY_THRESHOLD:
            return MoveClass.INACCURACY.value
        elif eval_loss <= MISTAKE_THRESHOLD:
            return MoveClass.MISTAKE.value
        else:
            return MoveClass.BLUNDER.value
    
    def _calculate_accuracy(self, acpl: float) -> float:
        """
        Convert ACPL to accuracy percentage (Lichess-style formula).
        Based on: accuracy = 103.1668 * exp(-0.04354 * acpl) - 3.1669
        Clamped to 0-100 range.
        """
        import math
        if acpl <= 0:
            return 100.0
        accuracy = 103.1668 * math.exp(-0.04354 * acpl) - 3.1669
        return max(0, min(100, accuracy))
    
    def _get_game_phase(self, board: chess.Board) -> str:
        """Determine game phase based on material."""
        # Count material
        queens = len(board.pieces(chess.QUEEN, chess.WHITE)) + len(board.pieces(chess.QUEEN, chess.BLACK))
        rooks = len(board.pieces(chess.ROOK, chess.WHITE)) + len(board.pieces(chess.ROOK, chess.BLACK))
        minors = (len(board.pieces(chess.BISHOP, chess.WHITE)) + len(board.pieces(chess.BISHOP, chess.BLACK)) +
                  len(board.pieces(chess.KNIGHT, chess.WHITE)) + len(board.pieces(chess.KNIGHT, chess.BLACK)))
        
        total_pieces = queens * 9 + rooks * 5 + minors * 3
        
        if board.fullmove_number <= 10:
            return "opening"
        elif total_pieces <= 15:
            return "endgame"
        else:
            return "middlegame"
    
    def analyze_game(self, pgn_text: str, max_moves: int = 200) -> Optional[GameAnalysis]:
        """
        Analyze a complete game from PGN text.
        
        Args:
            pgn_text: PGN string of the game
            max_moves: Maximum moves to analyze (for performance)
            
        Returns:
            GameAnalysis object with complete analysis
        """
        self._start_engine()
        
        try:
            pgn_io = io.StringIO(pgn_text)
            game = chess.pgn.read_game(pgn_io)
            
            if game is None:
                return None
            
            # Extract headers
            headers = game.headers
            
            # Extract game ID from site URL
            site = headers.get("Site", "")
            game_id = ""
            if "lichess.org" in site:
                match = re.search(r'lichess\.org/(\w+)', site)
                if match:
                    game_id = match.group(1)
            
            # Initialize analysis result
            analysis = GameAnalysis(
                game_id=game_id,
                site=site,
                date=headers.get("Date", ""),
                event=headers.get("Event", ""),
                opening=headers.get("Opening", "Unknown"),
                eco=headers.get("ECO", ""),
                time_control=headers.get("TimeControl", ""),
                result=headers.get("Result", "*"),
                termination=headers.get("Termination", ""),
            )
            
            # Initialize player stats
            white_elo = int(headers.get("WhiteElo", 0) or 0)
            black_elo = int(headers.get("BlackElo", 0) or 0)
            
            analysis.white = PlayerStats(
                name=headers.get("White", "White"),
                elo=white_elo,
                color="white"
            )
            analysis.black = PlayerStats(
                name=headers.get("Black", "Black"),
                elo=black_elo,
                color="black"
            )
            
            # Analyze moves
            board = game.board()
            move_count = 0
            
            white_losses = []
            black_losses = []
            phase_losses = {"opening": {"white": [], "black": []},
                          "middlegame": {"white": [], "black": []},
                          "endgame": {"white": [], "black": []}}
            
            # Get initial evaluation
            info = self.engine.analyse(board, chess.engine.Limit(time=self.analysis_time))
            prev_score = self._get_score(info)
            
            for move in game.mainline_moves():
                if move_count >= max_moves:
                    break
                
                move_count += 1
                fen_before = board.fen()
                player = "white" if board.turn == chess.WHITE else "black"
                move_number = board.fullmove_number
                phase = self._get_game_phase(board)
                
                # Get best move before playing
                best_info = self.engine.analyse(board, chess.engine.Limit(time=self.analysis_time))
                best_move_obj = best_info.get("pv", [None])[0]
                best_move = board.san(best_move_obj) if best_move_obj else ""
                
                # Play the actual move
                san = board.san(move)
                uci = move.uci()
                board.push(move)
                fen_after = board.fen()
                
                # Get evaluation after move
                info = self.engine.analyse(board, chess.engine.Limit(time=self.analysis_time))
                current_score = self._get_score(info)
                
                # Calculate loss (from the moving player's perspective)
                if player == "white":
                    eval_loss = prev_score - current_score
                else:
                    eval_loss = current_score - prev_score
                
                # Clamp extreme values
                eval_loss = max(-500, min(1000, eval_loss))
                
                # Classify move
                classification = self._classify_move(eval_loss)
                
                # Create move analysis
                move_analysis = MoveAnalysis(
                    move_number=move_number,
                    san=san,
                    uci=uci,
                    fen_before=fen_before,
                    fen_after=fen_after,
                    player=player,
                    eval_before=prev_score,
                    eval_after=current_score,
                    best_move=best_move,
                    eval_loss=max(0, eval_loss),  # Only count losses
                    classification=classification
                )
                analysis.moves.append(move_analysis)
                
                # Track losses for statistics
                loss_value = max(0, eval_loss)
                if player == "white":
                    white_losses.append(loss_value)
                    phase_losses[phase]["white"].append(loss_value)
                    if classification == MoveClass.BLUNDER.value:
                        analysis.white.blunders += 1
                    elif classification == MoveClass.MISTAKE.value:
                        analysis.white.mistakes += 1
                    elif classification == MoveClass.INACCURACY.value:
                        analysis.white.inaccuracies += 1
                    elif classification in [MoveClass.GREAT.value, MoveClass.BRILLIANT.value]:
                        analysis.white.great_moves += 1
                else:
                    black_losses.append(loss_value)
                    phase_losses[phase]["black"].append(loss_value)
                    if classification == MoveClass.BLUNDER.value:
                        analysis.black.blunders += 1
                    elif classification == MoveClass.MISTAKE.value:
                        analysis.black.mistakes += 1
                    elif classification == MoveClass.INACCURACY.value:
                        analysis.black.inaccuracies += 1
                    elif classification in [MoveClass.GREAT.value, MoveClass.BRILLIANT.value]:
                        analysis.black.great_moves += 1
                
                prev_score = current_score
            
            # Calculate final statistics
            if white_losses:
                analysis.white.acpl = statistics.mean(white_losses)
                analysis.white.accuracy = self._calculate_accuracy(analysis.white.acpl)
                analysis.white.total_moves = len(white_losses)
            
            if black_losses:
                analysis.black.acpl = statistics.mean(black_losses)
                analysis.black.accuracy = self._calculate_accuracy(analysis.black.acpl)
                analysis.black.total_moves = len(black_losses)
            
            # Calculate phase-specific ACPL
            for phase in ["opening", "middlegame", "endgame"]:
                if phase_losses[phase]["white"]:
                    analysis.opening_phase_acpl["white"] = statistics.mean(phase_losses["opening"]["white"]) if phase_losses["opening"]["white"] else 0
                    analysis.middlegame_phase_acpl["white"] = statistics.mean(phase_losses["middlegame"]["white"]) if phase_losses["middlegame"]["white"] else 0
                    analysis.endgame_phase_acpl["white"] = statistics.mean(phase_losses["endgame"]["white"]) if phase_losses["endgame"]["white"] else 0
                if phase_losses[phase]["black"]:
                    analysis.opening_phase_acpl["black"] = statistics.mean(phase_losses["opening"]["black"]) if phase_losses["opening"]["black"] else 0
                    analysis.middlegame_phase_acpl["black"] = statistics.mean(phase_losses["middlegame"]["black"]) if phase_losses["middlegame"]["black"] else 0
                    analysis.endgame_phase_acpl["black"] = statistics.mean(phase_losses["endgame"]["black"]) if phase_losses["endgame"]["black"] else 0
            
            return analysis
            
        except Exception as e:
            print(f"Error analyzing game: {e}")
            return None
    
    def analyze_pgn_file(self, filepath: str, max_games: int = 100, callback=None) -> List[GameAnalysis]:
        """
        Analyze multiple games from a PGN file.
        
        Args:
            filepath: Path to PGN file
            max_games: Maximum number of games to analyze
            callback: Optional callback function(current, total) for progress
            
        Returns:
            List of GameAnalysis objects
        """
        results = []
        
        try:
            with open(filepath, 'r') as f:
                content = f.read()
            
            # Split into individual games
            games = re.split(r'\n\n(?=\[Event )', content)
            games = [g.strip() for g in games if g.strip()]
            
            total = min(len(games), max_games)
            
            for i, game_text in enumerate(games[:max_games]):
                if callback:
                    callback(i + 1, total)
                
                analysis = self.analyze_game(game_text)
                if analysis:
                    results.append(analysis)
            
            return results
            
        except Exception as e:
            print(f"Error reading PGN file: {e}")
            return results
        finally:
            self._stop_engine()
    
    def close(self):
        """Clean up engine resources."""
        self._stop_engine()


# --- AGGREGATE STATISTICS ---

@dataclass
class ELOBracketStats:
    """Aggregate statistics for an ELO bracket."""
    elo_min: int
    elo_max: int
    games_count: int = 0
    avg_acpl: float = 0.0
    avg_accuracy: float = 0.0
    avg_blunders_per_game: float = 0.0
    avg_mistakes_per_game: float = 0.0
    avg_inaccuracies_per_game: float = 0.0
    opening_acpl: float = 0.0
    middlegame_acpl: float = 0.0
    endgame_acpl: float = 0.0
    common_openings: List[Tuple[str, int]] = field(default_factory=list)
    win_rate: float = 0.0
    draw_rate: float = 0.0
    loss_rate: float = 0.0
    
    def to_dict(self):
        return {
            'elo_range': f"{self.elo_min}-{self.elo_max}",
            'elo_min': self.elo_min,
            'elo_max': self.elo_max,
            'games_count': self.games_count,
            'avg_acpl': round(self.avg_acpl, 1),
            'avg_accuracy': round(self.avg_accuracy, 1),
            'avg_blunders_per_game': round(self.avg_blunders_per_game, 2),
            'avg_mistakes_per_game': round(self.avg_mistakes_per_game, 2),
            'avg_inaccuracies_per_game': round(self.avg_inaccuracies_per_game, 2),
            'opening_acpl': round(self.opening_acpl, 1),
            'middlegame_acpl': round(self.middlegame_acpl, 1),
            'endgame_acpl': round(self.endgame_acpl, 1),
            'common_openings': self.common_openings[:5],
            'win_rate': round(self.win_rate, 1),
            'draw_rate': round(self.draw_rate, 1),
            'loss_rate': round(self.loss_rate, 1),
        }


def calculate_elo_bracket_stats(analyses: List[GameAnalysis], elo_min: int, elo_max: int) -> ELOBracketStats:
    """
    Calculate aggregate statistics for games in an ELO bracket.
    """
    stats = ELOBracketStats(elo_min=elo_min, elo_max=elo_max)
    
    # Filter games by ELO
    filtered = []
    for a in analyses:
        avg_elo = (a.white.elo + a.black.elo) // 2
        if elo_min <= avg_elo <= elo_max:
            filtered.append(a)
    
    if not filtered:
        return stats
    
    stats.games_count = len(filtered)
    
    # Collect all player stats
    acpls = []
    accuracies = []
    blunders = []
    mistakes = []
    inaccuracies = []
    opening_acpls = []
    middlegame_acpls = []
    endgame_acpls = []
    openings = {}
    wins = draws = losses = 0
    
    for game in filtered:
        for player in [game.white, game.black]:
            if player.total_moves > 0:
                acpls.append(player.acpl)
                accuracies.append(player.accuracy)
                blunders.append(player.blunders)
                mistakes.append(player.mistakes)
                inaccuracies.append(player.inaccuracies)
        
        # Phase stats
        if game.opening_phase_acpl.get("white"):
            opening_acpls.append(game.opening_phase_acpl["white"])
        if game.opening_phase_acpl.get("black"):
            opening_acpls.append(game.opening_phase_acpl["black"])
        if game.middlegame_phase_acpl.get("white"):
            middlegame_acpls.append(game.middlegame_phase_acpl["white"])
        if game.middlegame_phase_acpl.get("black"):
            middlegame_acpls.append(game.middlegame_phase_acpl["black"])
        if game.endgame_phase_acpl.get("white"):
            endgame_acpls.append(game.endgame_phase_acpl["white"])
        if game.endgame_phase_acpl.get("black"):
            endgame_acpls.append(game.endgame_phase_acpl["black"])
        
        # Openings
        opening = game.opening or "Unknown"
        openings[opening] = openings.get(opening, 0) + 1
        
        # Results (from white's perspective for consistency)
        if game.result == "1-0":
            wins += 1
        elif game.result == "0-1":
            losses += 1
        elif game.result == "1/2-1/2":
            draws += 1
    
    # Calculate averages
    if acpls:
        stats.avg_acpl = statistics.mean(acpls)
    if accuracies:
        stats.avg_accuracy = statistics.mean(accuracies)
    if blunders:
        stats.avg_blunders_per_game = statistics.mean(blunders)
    if mistakes:
        stats.avg_mistakes_per_game = statistics.mean(mistakes)
    if inaccuracies:
        stats.avg_inaccuracies_per_game = statistics.mean(inaccuracies)
    if opening_acpls:
        stats.opening_acpl = statistics.mean(opening_acpls)
    if middlegame_acpls:
        stats.middlegame_acpl = statistics.mean(middlegame_acpls)
    if endgame_acpls:
        stats.endgame_acpl = statistics.mean(endgame_acpls)
    
    # Sort openings by frequency
    stats.common_openings = sorted(openings.items(), key=lambda x: -x[1])
    
    # Win rates
    total_games = wins + draws + losses
    if total_games > 0:
        stats.win_rate = (wins / total_games) * 100
        stats.draw_rate = (draws / total_games) * 100
        stats.loss_rate = (losses / total_games) * 100
    
    return stats


# --- CLI for testing ---
if __name__ == "__main__":
    import sys
    
    print("Chess Analysis Engine - Test Mode")
    print("=" * 40)
    
    if len(sys.argv) < 2:
        print("Usage: python analysis_engine.py <pgn_file>")
        sys.exit(1)
    
    filepath = sys.argv[1]
    print(f"Analyzing: {filepath}")
    
    analyzer = ChessAnalyzer()
    
    def progress(current, total):
        print(f"  Game {current}/{total}...")
    
    results = analyzer.analyze_pgn_file(filepath, max_games=20, callback=progress)
    
    print(f"\nAnalyzed {len(results)} games")
    
    for r in results:
        print(f"\n{r.white.name} ({r.white.elo}) vs {r.black.name} ({r.black.elo})")
        print(f"  Opening: {r.opening}")
        print(f"  White ACPL: {r.white.acpl:.1f} | Accuracy: {r.white.accuracy:.1f}%")
        print(f"  Black ACPL: {r.black.acpl:.1f} | Accuracy: {r.black.accuracy:.1f}%")
        print(f"  White: {r.white.blunders}B {r.white.mistakes}M {r.white.inaccuracies}I")
        print(f"  Black: {r.black.blunders}B {r.black.mistakes}M {r.black.inaccuracies}I")
    
    analyzer.close()
