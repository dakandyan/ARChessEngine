from .runtime import preload_hand_tracking

preload_hand_tracking()

import math
import json
import queue
import threading
import time
from pathlib import Path
import chess
from direct.showbase.ShowBase import ShowBase
from direct.gui.DirectGui import DirectButton
from direct.gui import DirectGuiGlobals as DGG
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import (AmbientLight, DirectionalLight, CardMaker, Texture,
    TransparencyAttrib, TextNode, Point2, Point3, Plane, Vec3, Filename,
    loadPrcFileData, LineSegs)
from .core import Gesture, data_directory, square_at
from .engine import Opponent
from .geometry import box, piece, apply_wood
from .tracking import Camera
from .sound import MoveSounds
from .theme import ACCENT, BACKGROUND, TEXT, load_fonts

try:
    from .puzzles import PuzzleGame, fetch_puzzle
except Exception:
    PuzzleGame = fetch_puzzle = None

try:
    from .physical_ui import PhysicalControls
except Exception:
    class PhysicalControls:
        pass

ROOT = Path(__file__).resolve().parents[1]


class ChessCam(PhysicalControls, ShowBase):
    def __init__(self, smoke=None, no_camera=False):
        loadPrcFileData('', 'window-title Chess Cam\nwin-size 1280 800\naudio-library-name null\nnotify-level warning')
        super().__init__()
        self.disableMouse()
        self.setBackgroundColor(*BACKGROUND)
        self.fonts = load_fonts(self.loader)
        self.preferences = {}
        try:
            saved = json.loads((data_directory() / 'settings.json').read_text())
            if isinstance(saved, dict):
                self.preferences = saved
        except (ValueError, OSError):
            pass
        self.mode = 'chess'
        self.overhead = False
        self.physical_initialized = False
        self.typing_move = False
        self.manual_move = None
        self.game_board = chess.Board()
        self.puzzle = None
        self.loading = False
        self.puzzle_generation = 0
        self.puzzle_results = queue.Queue()
        self.seen_puzzles = set()
        self.reply_time = 0
        self.selected = None
        self.drag_source = None
        self.promotion_choices = []
        self.gesture = Gesture(self.preferences.get('close', .32), self.preferences.get('opened', .48))
        self.camera_worker = None
        self.no_camera = no_camera or bool(smoke)
        self.last_seq = -1
        self.last_scan = 0
        self.hand_overlay = None
        self.hand_stamp = None
        self.opponent = Opponent(ROOT / 'assets/engine')
        self.engine_error = False
        self.engine_request = None
        self.sounds = MoveSounds(ROOT / 'assets/sounds')
        self._scene()
        self._controls()
        self.accept('mouse1', self.mouse_press)
        self.accept('mouse1-up', self.mouse_release)
        self.accept('escape', self.escape)
        for key in ('o','b','c','m','enter','q','r','n'):
            self.accept(key, self.key, [key])
        self.taskMgr.add(self.update, 'chess-cam')
        if not self.no_camera:
            self.restart_camera()
        self.smoke = smoke
        if smoke:
            self.taskMgr.doMethodLater(.8, self._screenshot, 'save-preview')

    @property
    def board(self):
        if self.mode == 'puzzle' and self.puzzle:
            return self.puzzle.board
        return self.game_board

    @property
    def player(self):
        if self.mode == 'puzzle' and self.puzzle:
            return self.puzzle.player
        return chess.WHITE

    def _controls(self):
        font = self.fonts.get('display', TextNode.getDefaultFont())
        self.title = OnscreenText(text='Chess Cam', pos=(0,.85), scale=.086, font=font,
            fg=TEXT, shadow=(.035,.04,.035,.9), align=TextNode.ACenter)
        self.puzzle_button = DirectButton(parent=self.a2dBottomRight, text='Puzzles',
            text_fg=BACKGROUND, frameColor=(ACCENT,(.83,.88,.73,1),(.79,.86,.68,1),ACCENT),
            text_scale=.046, text_pos=(0,-.014), relief=DGG.FLAT, frameSize=(-.22,.22,-.063,.063),
            pos=(-.30,0,.12), command=self.open_puzzle, rolloverSound=None, clickSound=None)
        self.status = OnscreenText(text='', pos=(0,-.87), scale=.035,
            fg=TEXT, bg=(.05,.06,.05,.86), align=TextNode.ACenter, mayChange=True)
        self.status.textNode.setWordwrap(51)
        self.camera_notice = OnscreenText(text='', pos=(.055,.08), parent=self.a2dBottomLeft,
            scale=.031, fg=TEXT, shadow=(0,0,0,1), align=TextNode.ALeft, mayChange=True)
        self.view_hint = OnscreenText(text='O  Overhead view', pos=(.055,.15), parent=self.a2dBottomLeft,
            scale=.032, fg=TEXT, shadow=(0,0,0,1), align=TextNode.ALeft, mayChange=True)
        self.cursor = OnscreenText(text='+', scale=.060, fg=ACCENT, shadow=(0,0,0,1), mayChange=True)
        self.cursor.setBin('fixed',220)
        self.cursor.hide()

    def message(self, text):
        self.status.setText(text)

    def restart_camera(self):
        if self.camera_worker:
            self.camera_worker.stop()
        self.camera_worker = Camera(ROOT/'assets/models/hand_landmarker.task',
            self.preferences.get('camera',0), self.preferences.get('width',1280), 'Auto')
        self.last_seq = -1
        self.camera_worker.start()

    def cancel_drag(self):
        if self.selected in self.pieces:
            self.pieces[self.selected].setPos(*self._xy(self.selected),.025)
        self.selected = None
        self.drag_source = None
        self._colors()

    def available(self):
        if self.loading or self.mode == 'physical' or self.promotion_choices:
            return False
        if self.mode == 'puzzle' and (not self.puzzle or self.puzzle.solved):
            return False
        return self.board.turn == self.player and not self.board.is_game_over()

    def over_button(self, pointer):
        if pointer is None:
            return False
        center = self.puzzle_button.getPos(self.aspect2d)
        return abs(pointer[0]*self.getAspectRatio()-center.x)<=.22 and abs(pointer[1]-center.z)<=.063

    def grab(self, pointer, source):
        if not self.available() or self.over_button(pointer):
            return
        square = self._board_square(pointer)
        if square is not None and self.board.color_at(square) == self.player:
            self.selected = square
            self.drag_source = source

    def drop(self, pointer):
        origin = self.selected
        target = self._board_square(pointer)
        self.cancel_drag()
        if origin is None or target is None or not self.available():
            return
        choices = []
        for move in self.board.legal_moves:
            if move.from_square == origin and move.to_square == target:
                choices.append(move)
        if len(choices) > 1:
            self.promotion_choices = choices
            self.message('Choose a promotion: Q, R, B or N.')
        elif choices:
            self.play_move(choices[0])

    def play_move(self, move):
        if not self.available() or move not in self.board.legal_moves:
            return
        capture = self.board.is_capture(move)
        if self.mode == 'puzzle':
            if not self.puzzle.play(move):
                self.message('That move isn’t in the solution. Try again.')
                return
            self.reply_time = time.monotonic()+.5
            self.puzzle_status()
        else:
            self.game_board.push(move)
            self.message('Leela is thinking.')
            self.game_over_message(self.board)
        self.sounds.play('capture' if capture else 'move', self.preferences.get('sound',True))
        self.refresh_board()

    def move_sound(self, board, move):
        self.sounds.play('capture' if board.is_capture(move) else 'move', self.preferences.get('sound',True))

    def game_over_message(self, board):
        outcome = board.outcome()
        if outcome:
            self.message(outcome.termination.name.replace('_',' ').capitalize()+'   '+outcome.result())
        return outcome is not None

    def mouse_press(self):
        pointer = self._mouse_pointer()
        if pointer is None or self.over_button(pointer) or self.typing_move:
            return
        if self.mode == 'physical':
            self.physical_click(((pointer[0]+1)/2, (1-pointer[1])/2))
        else:
            self.grab(pointer,'mouse')

    def mouse_release(self):
        if self.drag_source == 'mouse':
            self.drop(self._mouse_pointer())

    def change_mode(self, mode):
        if mode == 'physical' and not self.physical_initialized:
            if not hasattr(self, 'init_physical'):
                self.message('Real-board tracking is unavailable. Press O for the overhead chessboard.')
                return
            try:
                self.init_physical()
                self.physical_initialized = True
            except Exception:
                self.message('Real-board tracking could not start. Press O for the overhead chessboard.')
                return
        self.puzzle_generation += 1
        self.loading = False
        self.cancel_drag()
        self.promotion_choices = []
        self.gesture.reset()
        if self.mode == 'physical':
            self.leave_physical()
        self.opponent.cancel()
        self.engine_request = None
        self.engine_error = False
        self.mode = mode
        self.message('')
        if mode == 'physical':
            try:
                self.enter_physical()
            except Exception:
                self.mode = 'chess'
                self.board_root.show()
                self.refresh_board()
                self.message('Real-board tracking could not start. Your chess game is open.')
                return
            self.board_root.hide()
            self.cursor.hide()
            self.view_hint.hide()
            self.draw_hand(None)
        else:
            self.view_hint.show()
            self.board_root.show()
            self.refresh_board()

    def key(self, key):
        if self.typing_move:
            return
        if self.promotion_choices:
            for move in self.promotion_choices:
                if chess.piece_symbol(move.promotion) == key:
                    self.promotion_choices = []
                    self.play_move(move)
                    return
            return
        if key == 'o' and self.mode != 'physical':
            self.cancel_drag()
            self.gesture.reset()
            self.overhead = not self.overhead
            self.set_board_view()
            self.view_hint.setText('O  Angled view' if self.overhead else 'O  Overhead view')
        elif key == 'b':
            self.change_mode('chess' if self.mode == 'physical' else 'physical')
        elif key == 'r':
            self.engine_error = False
            self.engine_request = None
            if self.video.isHidden():
                self.restart_camera()
        elif self.mode == 'physical':
            if key == 'enter':
                self.physical_confirm()
            elif key == 'c':
                self.physical_recalibrate()
            elif key == 'm':
                self.physical_manual()

    def escape(self):
        if self.typing_move or self.manual_move:
            self.physical_cancel_entry()
        elif self.promotion_choices or self.selected is not None:
            self.cancel_drag()
            self.promotion_choices = []
            self.message('')
        elif self.mode != 'chess':
            self.change_mode('chess')

    def open_puzzle(self):
        if fetch_puzzle is None:
            self.message('Puzzles are unavailable. You can keep playing chess.')
            return
        if self.loading:
            return
        self.change_mode('puzzle')
        self.loading = True
        self.board_root.hide()
        self.message('Loading a Lichess puzzle…')
        generation = self.puzzle_generation
        excluded = self.seen_puzzles.copy()
        def load():
            try:
                puzzle = fetch_puzzle(excluded)
                self.puzzle_results.put((generation,puzzle,None))
            except Exception as error:
                self.puzzle_results.put((generation,None,str(error)))
        threading.Thread(target=load,daemon=True).start()

    def puzzle_status(self):
        if self.puzzle.solved:
            self.message('Puzzle solved. Press Puzzles for another.')
        elif self.puzzle.waiting_for_reply:
            self.message('Correct.')
        else:
            turn = 'White' if self.puzzle.player else 'Black'
            self.message(turn+' to move.')

    def update_puzzle(self, now):
        while not self.puzzle_results.empty():
            generation, puzzle, error = self.puzzle_results.get_nowait()
            if self.mode != 'puzzle' or generation != self.puzzle_generation:
                continue
            self.loading = False
            try:
                if error:
                    raise ValueError(error)
                game = PuzzleGame(puzzle)
                self.seen_puzzles.add(puzzle.id)
            except Exception as problem:
                self.puzzle = None
                self.change_mode('chess')
                self.message(str(problem) or 'Could not open the puzzle. Your chess game is open.')
                continue
            self.puzzle = game
            self.board_root.show()
            self.refresh_board()
            self.puzzle_status()
        if self.mode == 'puzzle' and not self.loading and self.puzzle and self.puzzle.waiting_for_reply and now >= self.reply_time:
            before = self.puzzle.board.copy(stack=False)
            move = self.puzzle.reply()
            self.move_sound(before, move)
            self.refresh_board()
            self.puzzle_status()

    def update_engine(self):
        if self.mode == 'puzzle':
            return
        board = self.real_board if self.mode == 'physical' else self.game_board
        while not self.opponent.results.empty():
            token, position, move, error = self.opponent.results.get_nowait()
            if token != self.opponent.generation or position != board.fen():
                continue
            if error or move not in board.legal_moves:
                self.engine_error = True
                self.message((error or 'Invalid engine move.')+' Press R to retry.')
            elif self.mode == 'physical':
                self.physical_show_arrow(move)
            else:
                self.move_sound(board,move)
                board.push(move)
                self.refresh_board()
                self.message('')
                self.game_over_message(board)
        if self.mode == 'physical' and (self.tracker.reference is None or self.expected_move or self.tracker.needs_calibration):
            return
        if board.turn == chess.BLACK and not board.is_game_over() and not self.engine_error and not self.opponent.busy:
            position = board.fen()
            if self.engine_request != position:
                self.engine_request = position
                self.opponent.request(board, position, .65)

    def update(self, task):
        now = time.monotonic()
        self.update_camera(now)
        if self.drag_source == 'mouse':
            self.drag_preview(self._mouse_pointer())
        self.update_puzzle(now)
        self.update_engine()
        return task.cont

    def update_camera(self, now):
        if not self.camera_worker:
            return
        frame, seq, sample, status, captured = self.camera_worker.snapshot()
        if frame is None or now-captured > .75:
            self.video.hide()
            self.cursor.hide()
            self.draw_hand(None)
            self.hand_stamp = None
            if self.drag_source == 'hand':
                self.cancel_drag()
            self.gesture.reset()
            if self.mode == 'physical':
                self.physical_frame(None,now,False)
            self.camera_notice.setText('Camera unavailable. Press R to retry.' if status!='Opening camera...' else status)
            return
        display = frame[:,::-1] if self.mode == 'physical' else frame
        fresh = seq != self.last_seq
        if fresh:
            height,width = display.shape[:2]
            if self.video_texture.getXSize()!=width or self.video_texture.getYSize()!=height:
                self.video_texture.setup2dTexture(width,height,Texture.TUnsignedByte,Texture.FRgb8)
            self.video_texture.setRamImageAs(display[::-1].tobytes(),'RGB')
            self.last_seq = seq
        self.video.show()
        fov = self.camLens.getFov()
        self.video.setScale(40*math.tan(math.radians(fov.x/2)),1,40*math.tan(math.radians(fov.y/2)))
        if sample and now-sample.timestamp>.25:
            sample = None
        self.camera_notice.setText(status[:95] if 'unavailable' in status.lower() else '')
        if self.mode == 'physical':
            if fresh and now-self.last_scan >= .10:
                self.last_scan = now
                self.physical_frame(display,now,sample is not None)
            return
        event = self.gesture.update(sample,now)
        if event == 'cancel' and self.drag_source == 'hand':
            self.cancel_drag()
        if sample is None or self.gesture.cursor is None:
            self.cursor.hide()
            self.draw_hand(None)
            self.hand_stamp = None
            return
        if sample.timestamp != self.hand_stamp:
            self.draw_hand(sample)
            self.hand_stamp = sample.timestamp
        x,y = self.gesture.cursor
        pointer = (2*x-1,1-2*y)
        self.cursor.setPos(pointer[0] * self.getAspectRatio(), pointer[1])
        self.cursor.show()
        if self.drag_source == 'mouse':
            return
        if event == 'grab':
            if self.over_button(pointer):
                self.open_puzzle()
            else:
                self.grab(pointer,'hand')
        if event == 'release' and self.drag_source == 'hand':
            self.drop(pointer)
        self.drag_preview(pointer)

    def drag_preview(self, pointer):
        if self.selected is None:
            return
        square = self._board_square(pointer)
        if square is not None:
            self.pieces[self.selected].setPos(*self._xy(square),.22)
        self._colors(square)

    def destroy(self):
        if getattr(self,'camera_worker',None):
            self.camera_worker.stop()
        if hasattr(self,'opponent'):
            self.opponent.cancel()
        super().destroy()


    def set_board_view(self):
        if self.overhead:
            self.camera.setPos(0, 0, 21)
            self.camera.setHpr(0, -90, 0)
        else:
            self.camera.setPos(0, -13.7, 16)
            self.camera.lookAt(0, 0, 0)

    def _scene(self):
        self.camLens.setFov(47)
        self.camLens.setNearFar(.1,100)
        self.set_board_view()
        ambient = AmbientLight('ambient')
        ambient.setColor((.48,.46,.40,1))
        self.render.setLight(self.render.attachNewNode(ambient))
        light = DirectionalLight('key')
        light.setColor((.80,.76,.65,1))
        node = self.render.attachNewNode(light)
        node.setHpr(-25,-55,0)
        self.render.setLight(node)
        self.board_root = self.render.attachNewNode('board')
        slab = box('base',4.14,4.14,.12)
        slab.reparentTo(self.board_root)
        slab.setZ(-.16)
        slab.setTransparency(TransparencyAttrib.MAlpha)
        apply_wood(slab,white=False,board=True)
        slab.setColor(1,1,1,.48)
        slab.setDepthWrite(False)
        self.tiles = {}
        for square in chess.SQUARES:
            tile = box('square',.487,.487,.018)
            tile.reparentTo(self.board_root)
            tile.setPos(*self._xy(square),-.015)
            tile.setTransparency(TransparencyAttrib.MAlpha)
            apply_wood(tile,white=(chess.square_file(square)+chess.square_rank(square))%2!=0,board=True)
            self.tiles[square] = tile
        for i in range(8):
            for text, x, y in [(chess.FILE_NAMES[i],i-3.5,-4.36),(str(i+1),-4.36,i-3.5)]:
                label = TextNode('coordinate')
                label.setText(text)
                label.setAlign(TextNode.ACenter)
                label.setTextColor(*ACCENT)
                node = self.board_root.attachNewNode(label)
                node.setPos(x,y,.02)
                node.setP(-90)
                node.setScale(.22)
        self.pieces = {}
        self.refresh_board()
        card = CardMaker('camera-background')
        card.setFrameFullscreenQuad()
        self.video = self.camera.attachNewNode(card.generate())
        self.video.setPos(0,40,0)
        self.video.setLightOff()
        self.video.setBin('background',-20)
        self.video.setDepthWrite(False)
        self.video.setDepthTest(False)
        self.video.setColor(.92,.92,.90,1)
        self.video.hide()
        self.video_texture = Texture('camera')
        self.video.setTexture(self.video_texture)

    @staticmethod
    def _xy(square):
        return chess.square_file(square)-3.5, chess.square_rank(square)-3.5

    def refresh_board(self):
        for node in self.pieces.values():
            node.removeNode()
        self.pieces = {}
        self.board_root.setH(0 if self.player else 180)
        for square, man in self.board.piece_map().items():
            node = piece(man.piece_type,man.color)
            node.reparentTo(self.board_root)
            node.setPos(*self._xy(square),.025)
            if not man.color:
                node.setH(180)
            self.pieces[square] = node
        self._colors()

    def _colors(self, hover=None):
        legal = set()
        if self.selected is not None:
            legal = {move.to_square for move in self.board.legal_moves if move.from_square==self.selected}
        last = self.board.peek() if self.board.move_stack else None
        checked = self.board.king(self.board.turn) if self.board.is_check() else None
        for square,tile in self.tiles.items():
            dark = (chess.square_file(square)+chess.square_rank(square))%2==0
            color = (1,1,1,.64) if dark else (1,1,1,.58)
            if last and square in (last.from_square,last.to_square):
                color = (.92,1,.73,.72)
            if square==hover:
                color = (.93,1,.80,.72)
            if square in legal:
                color = (.62,1,.63,.75)
            if square==self.selected:
                color = (.82,1,.54,.77)
            if square==checked:
                color = (1,.37,.29,.75)
            tile.setColor(*color)

    def _board_square(self, pointer):
        if pointer is None:
            return None
        near,far = Point3(),Point3()
        self.camLens.extrude(Point2(*pointer),near,far)
        start = self.board_root.getRelativePoint(self.camera,near)
        end = self.board_root.getRelativePoint(self.camera,far)
        hit = Point3()
        if Plane(Vec3(0,0,1),Point3(0,0,0)).intersectsLine(hit,start,end):
            return square_at(hit.x,hit.y)
        return None

    def _mouse_pointer(self):
        if self.mouseWatcherNode and self.mouseWatcherNode.hasMouse():
            point = self.mouseWatcherNode.getMouse()
            return point.x,point.y
        return None

    def draw_hand(self,sample):
        if self.hand_overlay:
            self.hand_overlay.removeNode()
            self.hand_overlay = None
        if not sample or not sample.landmarks:
            return
        lines = LineSegs('tracked-hand')
        lines.setThickness(3)
        lines.setColor(*ACCENT)
        aspect = self.getAspectRatio()
        for chain in ((0,1,2,3,4),(0,5,6,7,8),(5,9,10,11,12),
                      (9,13,14,15,16),(13,17,18,19,20),(17,0)):
            for i,index in enumerate(chain):
                x,y = sample.landmarks[index]
                point = ((x*2-1)*aspect,0,1-y*2)
                if i == 0:
                    lines.moveTo(*point)
                else:
                    lines.drawTo(*point)
        self.hand_overlay = self.aspect2d.attachNewNode(lines.create())
        self.hand_overlay.setBin('fixed',210)
        self.hand_overlay.setDepthTest(False)
        self.hand_overlay.setDepthWrite(False)

    def _screenshot(self,task):
        self.smoke.parent.mkdir(parents=True,exist_ok=True)
        if not self.win.saveScreenshot(Filename.fromOsSpecific(str(self.smoke))):
            raise RuntimeError('Screenshot could not be saved')
        self.userExit()
        return task.done
