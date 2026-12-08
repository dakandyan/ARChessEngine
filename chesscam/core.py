from __future__ import annotations
from dataclasses import dataclass
import io
import json
import math
import os
from pathlib import Path
import chess
import chess.pgn


def data_directory() -> Path:
    path = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'ChessCam'
    path.mkdir(parents=True, exist_ok=True)
    return path


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


class Game:
    def __init__(self, player=chess.WHITE):
        self.board = chess.Board()
        self.player = player
        self.revision = 0
        self.claimed_draw = False

    @property
    def finished(self):
        return self.claimed_draw or self.board.is_game_over()

    def move(self, move):
        if self.finished or move not in self.board.legal_moves:
            return False
        self.board.push(move)
        self.revision += 1
        return True

    def undo(self):
        if not self.board.move_stack:
            return False
        self.board.pop()
        if self.board.turn != self.player and self.board.move_stack:
            self.board.pop()
        self.claimed_draw = False
        self.revision += 1
        return True

    def reset(self, player):
        self.board.reset()
        self.player = player
        self.claimed_draw = False
        self.revision += 1

    def claim(self):
        if not self.finished and self.board.turn == self.player and self.board.can_claim_draw():
            self.claimed_draw = True
            self.revision += 1
            return True
        return False

    def pgn(self):
        game = chess.pgn.Game.from_board(self.board)
        game.headers['Event'] = 'Chess Cam local game'
        game.headers['White'] = 'You' if self.player else 'Leela Chess Zero'
        game.headers['Black'] = 'Leela Chess Zero' if self.player else 'You'
        game.headers['Result'] = '1/2-1/2' if self.claimed_draw else self.board.result()
        return str(game)

    def save(self, path):
        atomic_json(Path(path), {'version': 1, 'player': self.player,
                    'pgn': self.pgn(), 'claimed_draw': self.claimed_draw})

    def load(self, path):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if data.get('version') != 1 or type(data.get('player')) is not bool:
            raise ValueError('Unrecognized save format')
        game = chess.pgn.read_game(io.StringIO(data['pgn']))
        if game is None or game.errors:
            raise ValueError('Invalid saved game')
        board = game.board()
        for move in game.mainline_moves():
            if move not in board.legal_moves:
                raise ValueError('Invalid saved move')
            board.push(move)
        self.board = board
        self.player = data['player']
        self.claimed_draw = bool(data.get('claimed_draw', False))
        self.revision += 1


@dataclass(frozen=True)
class HandSample:
    timestamp: float
    x: float
    y: float
    pinch_ratio: float
    hand: str = ''
    landmarks: tuple = ()


class Gesture:
    def __init__(self, close=.32, opened=.48):
        self.close = close
        self.opened = opened
        self.reset()

    def reset(self):
        self.hand = None
        self.armed = False
        self.pinched = False
        self.candidate = None
        self.candidate_since = 0.
        self.last_seen = None
        self.last_timestamp = -1.
        self.cursor = None

    def update(self, sample: HandSample | None, now: float):
        if sample is None:
            self.candidate = None
            if self.last_seen is not None and now - self.last_seen >= .25:
                was_pinched = self.pinched
                self.reset()
                return 'cancel' if was_pinched else None
            return None
        if sample.timestamp <= self.last_timestamp:
            return None
        if self.hand is not None and sample.hand != self.hand:
            was_pinched = self.pinched
            self.reset()
            if was_pinched:
                return 'cancel'
        self.hand = sample.hand
        self.last_timestamp = sample.timestamp
        self.last_seen = now
        previous = self.cursor
        self.cursor = (sample.x, sample.y) if previous is None else (
            previous[0] + .4 * (sample.x - previous[0]),
            previous[1] + .4 * (sample.y - previous[1]))
        if not self.armed:
            if sample.pinch_ratio >= self.opened:
                self.armed = True
            return None
        target = True if sample.pinch_ratio < self.close else (
            False if sample.pinch_ratio > self.opened else self.pinched)
        if target == self.pinched:
            self.candidate = None
            return None
        if self.candidate != target:
            self.candidate, self.candidate_since = target, now
            return None
        if now - self.candidate_since >= .1:
            self.pinched = target
            self.candidate = None
            return 'grab' if target else 'release'
        return None


def square_at(x, y):
    if not (-4 <= x < 4 and -4 <= y < 4):
        return None
    return chess.square(math.floor(x + 4), math.floor(y + 4))
