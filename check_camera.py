import time
from pathlib import Path
from chesscam.tracking import Camera

if __name__ == '__main__':
    worker=Camera(Path(__file__).resolve().parent/'assets'/'models'/'hand_landmarker.task')
    worker.start()
    try:
        for _ in range(10):
            time.sleep(1)
            frame,sequence,sample,status,captured_at=worker.snapshot()
            print({'frames':sequence,'resolution':None if frame is None else list(frame.shape),
                   'hand_detected':sample is not None,'status':status},flush=True)
    finally:
        worker.stop()
    print('Camera released.',flush=True)
