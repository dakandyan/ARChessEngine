from dataclasses import dataclass
import io
import json
import re
import urllib.error
import urllib.request

import chess
import chess.pgn

PUZZLE_URL = 'https://lichess.org/api/puzzle/next'


@dataclass(frozen=True)
class Puzzle:
    id: str
    fen: str
    solution: tuple[str, ...]
    source_url: str
    source: str = 'lichess'

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id:
            raise ValueError('Puzzle ID is missing')
        board = chess.Board(self.fen)
        if not board.is_valid():
            raise ValueError('Puzzle position is not legal')
        if not self.solution or isinstance(self.solution, str):
            raise ValueError('Puzzle has no valid solution')
        object.__setattr__(self, 'solution', tuple(self.solution))
        for text in self.solution:
            if not isinstance(text, str):
                raise ValueError('Puzzle move is not text')
            move = chess.Move.from_uci(text)
            if move not in board.legal_moves:
                raise ValueError('Puzzle solution contains an illegal move')
            board.push(move)


class PuzzleSourceError(RuntimeError):
    pass


def parse_lichess(payload):
    data = payload['puzzle']
    game = chess.pgn.read_game(io.StringIO(payload['game']['pgn']))
    if game is None or game.errors:
        raise ValueError('Lichess game could not be read')

    board = game.board()
    moves = list(game.mainline_moves())
    initial = data['initialPly']
    if type(initial) is not int or initial < 0 or initial >= len(moves):
        raise ValueError('Puzzle setup move is outside the game')

    for index in range(initial + 1):
        move = moves[index]
        if move not in board.legal_moves:
            raise ValueError('Lichess game contains an illegal move')
        board.push(move)

    identity = data['id']
    if not isinstance(identity, str) or not re.fullmatch(r'[A-Za-z0-9]+', identity):
        raise ValueError('Puzzle ID is invalid')
    return Puzzle(
        'lichess:' + identity,
        board.fen(),
        data['solution'],
        'https://lichess.org/training/' + identity,
    )


def _request_json(url):
    request = urllib.request.Request(url, headers={
        'User-Agent': 'ChessCam/2.0 (local chess puzzle player)',
        'Accept': 'application/json',
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            body = response.read(2_000_001)
        if len(body) > 2_000_000:
            raise PuzzleSourceError('Lichess sent an unexpectedly large response. Try again later.')
        return json.loads(body)
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise PuzzleSourceError('Lichess is busy. Wait a minute, then press Puzzles again.') from error
        raise PuzzleSourceError('Lichess returned HTTP ' + str(error.code) + '. Try again later.') from error
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
        raise PuzzleSourceError('Could not load a puzzle. Check your connection, then press Puzzles again.') from error


def fetch_puzzle(exclude_ids=None):
    excluded = set(exclude_ids or ())
    for attempt in range(3):
        try:
            puzzle = parse_lichess(_request_json(PUZZLE_URL))
        except PuzzleSourceError:
            raise
        except (KeyError, TypeError, ValueError, IndexError) as error:
            raise PuzzleSourceError('The puzzle data could not be checked. Try another puzzle later.') from error
        if puzzle.id not in excluded:
            return puzzle
    raise PuzzleSourceError('Lichess repeated a recent puzzle. Wait a moment, then press Puzzles again.')


class PuzzleGame:
    def __init__(self, puzzle):
        self.puzzle = puzzle
        self.board = chess.Board(puzzle.fen)
        self.player = self.board.turn
        self.index = 0

    @property
    def solved(self):
        return self.index >= len(self.puzzle.solution)

    @property
    def waiting_for_reply(self):
        return not self.solved and self.board.turn != self.player

    def play(self, move):
        if self.solved or self.waiting_for_reply:
            return False
        if not isinstance(move, chess.Move) or move not in self.board.legal_moves:
            return False
        if move.uci() != self.puzzle.solution[self.index]:
            return False
        self.board.push(move)
        self.index += 1
        return True

    def reply(self):
        if not self.waiting_for_reply:
            return None
        move = chess.Move.from_uci(self.puzzle.solution[self.index])
        if move not in self.board.legal_moves:
            raise ValueError('The puzzle board no longer matches its solution')
        self.board.push(move)
        self.index += 1
        return move
