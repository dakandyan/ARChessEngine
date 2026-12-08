import queue
import subprocess
import threading
import time
from pathlib import Path

import chess


class Opponent:
    def __init__(self, root):
        self.root = Path(root)
        self.results = queue.Queue()
        self.lock = threading.Lock()
        self.engine = None
        self.generation = 0
        self.busy = False

    def cancel(self):
        with self.lock:
            self.generation += 1
            process = self.engine
            self.engine = None
            self.busy = False
        self._close(process)

    def request(self, board, revision, seconds):
        with self.lock:
            if self.busy:
                return
            self.busy = True
            token = self.generation
        position = board.copy(stack=True)
        worker = threading.Thread(target=self._run,
            args=(position, revision, seconds, token), daemon=True)
        worker.start()

    @staticmethod
    def _close(process):
        if process is None:
            return
        try:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=.3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=.3)
        except (OSError, subprocess.TimeoutExpired):
            pass

    @staticmethod
    def _send(process, command):
        process.stdin.write(command + '\n')
        process.stdin.flush()

    def _wait_for(self, process, lines, prefix, seconds, token):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if token != self.generation:
                return None
            try:
                line = lines.get(timeout=.1)
            except queue.Empty:
                if process.poll() is not None:
                    raise RuntimeError('Chess engine stopped before returning a move.')
                continue
            if line.startswith(prefix):
                return line
        raise TimeoutError('Chess engine took too long. Try again.')

    def _run(self, board, revision, seconds, token):
        process = None
        try:
            candidates = list(self.root.rglob('lc0.exe'))
            networks = list(self.root.rglob('*.pb.gz'))
            if not candidates or not networks:
                raise RuntimeError('Chess engine files are missing. Run Setup.ps1.')
            if token != self.generation:
                return
            command = [str(candidates[0]), '--weights=' + str(networks[0])]
            process = subprocess.Popen(command, cwd=str(candidates[0].parent),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            with self.lock:
                if token != self.generation:
                    return
                self.engine = process

            lines = queue.Queue()
            def read_lines():
                try:
                    for line in process.stdout:
                        lines.put(line.strip())
                except (OSError, ValueError):
                    pass
            threading.Thread(target=read_lines, daemon=True).start()

            self._send(process, 'uci')
            if self._wait_for(process, lines, 'uciok', 10, token) is None:
                return
            self._send(process, 'setoption name Threads value 2')
            self._send(process, 'isready')
            if self._wait_for(process, lines, 'readyok', 10, token) is None:
                return

            position = 'position fen ' + board.root().fen()
            if board.move_stack:
                position += ' moves'
                for move in board.move_stack:
                    position += ' ' + move.uci()
            self._send(process, position)
            self._send(process, 'go movetime ' + str(max(1, int(seconds * 1000))))
            reply = self._wait_for(process, lines, 'bestmove ', max(10, seconds + 10), token)
            if reply is None:
                return
            words = reply.split()
            move = chess.Move.from_uci(words[1])
            if move not in board.legal_moves:
                raise RuntimeError('Chess engine returned an invalid move.')
            if token == self.generation:
                self.results.put((token, revision, move, None))
        except Exception as exc:
            if token == self.generation:
                self.results.put((token, revision, None, str(exc) or type(exc).__name__))
        finally:
            self._close(process)
            with self.lock:
                if token == self.generation:
                    self.engine = None
                    self.busy = False
