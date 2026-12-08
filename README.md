# Chess Cam
```https://youtu.be/UuM6soe1NFg```
video for final project



Play chess against Leela Chess Zero on a wooden board drawn over your webcam feed. You play White. Point at one of your pieces, pinch your thumb and index finger together, move to the destination, then open your hand. Mouse dragging also works.

## Run on Windows
# note from Qeni
1. Open the repository folder in VS Code. You should see `main.py` and `Setup.ps1` together.
2. Install 64-bit Python 3.11 or uv. From PowerShell in the repository folder, run the setup command once.

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\Setup.ps1
   ```

3. open the main python file and run it in visual studio code.

Setup installs dependencies and the hand-tracking model, the Leela engine, and its neural network. The board is locally processed. 


## Play a puzzle

Click **Puzzles** to load a free public Lichess puzzle. Play the first move on the virtual board. Afterward, it relays the message to Lichess, waits for the correct answer, and will prompt the user until the move is right. If it is right, it will ask the user to click puzzles for more. Press **Esc** to return to your chess game. Loading a puzzle needs internet access.

