# Chess Cam

Play chess against Leela Chess Zero on a wooden board drawn over your webcam feed. You play White. Point at one of your pieces, pinch your thumb and index finger together, move to the destination, then open your hand. Mouse dragging also works.

## Run on Windows

1. Open the repository folder in VS Code. You should see `main.py` and `Setup.ps1` together.
2. Install 64-bit Python 3.11 or uv. From PowerShell in the repository folder, run the setup command once.

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\Setup.ps1
   ```

3. Open **main.py** and click **▶ Run Python File** in the upper right. You can also press **F5**. Chess Cam opens the camera and starts hand tracking.

Setup installs the dependencies and downloads the hand model, the Leela engine and its neural network. The code generates the wooden pieces and their grain. The move and capture sounds included here come from the project's own sound generator.

## Overhead view

Press **O** to look straight down at the virtual board. Press **O** again to return to the angled view. Your pieces stay where they are. You can use either view for chess and puzzles.

Physical-board tracking is unavailable in this version. Pressing **B** displays a message and leaves your game open.

## Play a puzzle

Click **Puzzles** to load a free public Lichess puzzle. Play the first move on the virtual board. After a correct move, the app plays Lichess's reply. Continue until you finish the line. A wrong move leaves the position available for another try. Press **Esc** to return to your chess game. Loading a puzzle needs internet access.

## If something goes wrong

- If the camera image is missing, close other apps using the camera and allow desktop apps to use it in Windows camera settings. Press **R** to retry. You can still drag pieces with the mouse.
- If the camera works but a pinch does nothing, hold an open hand in view before pinching. Keep your fingertips lit. The hand detector sees the camera image before the game draws the board over it.
- To check the camera separately, close Chess Cam and run `.\.venv\Scripts\python.exe .\check_camera.py` from the repository folder.
- If a puzzle does not load, check your connection. If Lichess asks you to wait, try **Puzzles** again in a minute.
