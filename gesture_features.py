"""
Camera-based gesture features: virtual mouse and hand-pinch volume control.

Both use the webcam + HandTrackingModule, so only ONE can run at a time.
Starting one always stops the other first — CameraFeatureManager guarantees
the camera is fully released before the new mode claims it.
"""

import threading
import time

import cv2
import numpy as np
import pyautogui

import HandTrackingModule as htm
from config import (
    WCAM, HCAM, HAND_RANGE,
    FRAME_R, SMOOTHENING, NUDGE_SPEED, DIR_MARGIN, CLICK_COOLDOWN,
)
from volume_control import get_volume_interface


class CameraFeatureManager:
    def __init__(self):
        self.active_mode = None  # None | 'mouse' | 'volume'
        self.thread = None
        self.stop_event = threading.Event()
        self.lock = threading.Lock()

    def stop_current(self):
        with self.lock:
            thread = self.thread
            stop_event = self.stop_event
        if thread and thread.is_alive():
            stop_event.set()
            thread.join(timeout=5)
        with self.lock:
            self.active_mode = None
            self.thread = None
            self.stop_event = threading.Event()

    def start_mouse(self):
        if self.active_mode == 'mouse':
            return
        self.stop_current()
        stop_event = threading.Event()
        thread = threading.Thread(target=self._run_virtual_mouse, args=(stop_event,), daemon=True)
        with self.lock:
            self.stop_event = stop_event
            self.thread = thread
            self.active_mode = 'mouse'
        thread.start()

    def start_volume(self):
        if self.active_mode == 'volume':
            return
        self.stop_current()
        stop_event = threading.Event()
        thread = threading.Thread(target=self._run_gesture_volume, args=(stop_event,), daemon=True)
        with self.lock:
            self.stop_event = stop_event
            self.thread = thread
            self.active_mode = 'volume'
        thread.start()

    # ------------------------------------------------------------
    # Virtual mouse loop
    # ------------------------------------------------------------
    def _run_virtual_mouse(self, stop_event):
        win_name = "Virtual Mouse"
        pyautogui.FAILSAFE = False
        wScr, hScr = pyautogui.size()

        pTime = 0
        plocX, plocY = 0, 0
        clocX, clocY = 0, 0
        lastClickTime = 0

        cap = cv2.VideoCapture(0)
        cap.set(3, WCAM)
        cap.set(4, HCAM)
        detector = htm.handDetector(maxHands=1)

        try:
            while not stop_event.is_set():
                success, img = cap.read()
                if not success:
                    break
                img = cv2.flip(img, 1)
                img = detector.findHands(img)
                lmList, bbox = detector.findPosition(img, draw=False)
                fingers = detector.fingersUp()
                now = time.time()

                cv2.rectangle(img, (FRAME_R, FRAME_R), (WCAM - FRAME_R, HCAM - FRAME_R), (255, 0, 255), 2)

                if len(lmList) != 0:
                    fist = fingers == [0, 0, 0, 0, 0]
                    indexOnly = fingers[1] == 1 and fingers[2] == 0 and fingers[3] == 0 and fingers[4] == 0
                    thumbOnly = fingers[0] == 1 and fingers[1] == 0 and fingers[2] == 0 and fingers[3] == 0 and fingers[4] == 0
                    clickSign = fingers[1] == 1 and fingers[2] == 1 and fingers[3] == 0 and fingers[4] == 0
                    openHand = fingers == [1, 1, 1, 1, 1]

                    if fist:
                        palmX, palmY = lmList[9][1:]
                        x3 = np.interp(palmX, (FRAME_R, WCAM - FRAME_R), (0, wScr))
                        y3 = np.interp(palmY, (FRAME_R, HCAM - FRAME_R), (0, hScr))
                        clocX = plocX + (x3 - plocX) / SMOOTHENING
                        clocY = plocY + (y3 - plocY) / SMOOTHENING
                        pyautogui.moveTo(clocX, clocY)
                        cv2.circle(img, (palmX, palmY), 15, (255, 0, 255), cv2.FILLED)
                        plocX, plocY = clocX, clocY

                    elif indexOnly:
                        tipX, tipY = lmList[8][1:]
                        mcpX, mcpY = lmList[5][1:]
                        dx, dy = tipX - mcpX, tipY - mcpY
                        if abs(dx) > abs(dy) and dx < -DIR_MARGIN:
                            pyautogui.moveRel(-NUDGE_SPEED, 0)
                            cv2.putText(img, "Left", (150, 260), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)
                        elif abs(dy) > abs(dx) and dy < -DIR_MARGIN:
                            pyautogui.moveRel(0, -NUDGE_SPEED)
                            cv2.putText(img, "Up", (150, 260), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)
                        elif abs(dy) > abs(dx) and dy > DIR_MARGIN:
                            pyautogui.moveRel(0, NUDGE_SPEED)
                            cv2.putText(img, "Down", (150, 260), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)
                        plocX, plocY = pyautogui.position()

                    elif thumbOnly:
                        tipX, tipY = lmList[4][1:]
                        mcpX, mcpY = lmList[2][1:]
                        dx, dy = tipX - mcpX, tipY - mcpY
                        if abs(dx) > abs(dy) and dx > DIR_MARGIN:
                            pyautogui.moveRel(NUDGE_SPEED, 0)
                            cv2.putText(img, "Right", (150, 260), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)
                        plocX, plocY = pyautogui.position()

                    elif clickSign:
                        if now - lastClickTime > CLICK_COOLDOWN:
                            pyautogui.click()
                            lastClickTime = now
                            cv2.putText(img, "Click", (150, 300), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)

                    elif openHand:
                        curX, curY = pyautogui.position()
                        if curY < hScr / 2:
                            pyautogui.scroll(40)
                            cv2.putText(img, "Scroll Up", (150, 300), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)
                        else:
                            pyautogui.scroll(-40)
                            cv2.putText(img, "Scroll Down", (150, 300), cv2.FONT_HERSHEY_PLAIN, 2, (0, 255, 0), 2)

                cTime = time.time()
                fps = 1 / (cTime - pTime) if cTime != pTime else 0
                pTime = cTime
                cv2.putText(img, f'FPS: {int(fps)}', (20, 50), cv2.FONT_HERSHEY_PLAIN, 3, (255, 0, 0), 3)

                cv2.imshow(win_name, img)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
        finally:
            cap.release()
            cv2.destroyWindow(win_name)
            self.active_mode = None

    # ------------------------------------------------------------
    # Gesture volume control loop
    # ------------------------------------------------------------
    def _run_gesture_volume(self, stop_event):
        win_name = "Volume Control"
        detector = htm.handDetector(detectionCon=0.7)

        vol_iface = get_volume_interface()
        vol_range = vol_iface.GetVolumeRange()
        min_vol, max_vol = vol_range[0], vol_range[1]
        volBar = 400
        volPer = 0
        pTime = 0

        cap = cv2.VideoCapture(0)
        cap.set(3, WCAM)
        cap.set(4, HCAM)

        try:
            while not stop_event.is_set():
                success, img = cap.read()
                if not success:
                    break
                img = detector.findHands(img)
                lmList, bbox = detector.findPosition(img, draw=False)

                if len(lmList) != 0:
                    x1, y1 = lmList[4][1], lmList[4][2]
                    x2, y2 = lmList[8][1], lmList[8][2]
                    cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

                    cv2.circle(img, (x1, y1), 15, (255, 0, 255), cv2.FILLED)
                    cv2.circle(img, (x2, y2), 15, (255, 0, 255), cv2.FILLED)
                    cv2.line(img, (x1, y1), (x2, y2), (255, 0, 255), 3)

                    length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5

                    vol = np.interp(length, HAND_RANGE, [min_vol, max_vol])
                    volBar = np.interp(length, HAND_RANGE, [400, 150])
                    volPer = np.interp(length, HAND_RANGE, [0, 100])
                    vol_iface.SetMasterVolumeLevel(vol, None)

                    if length < 50:
                        cv2.circle(img, (cx, cy), 15, (0, 255, 0), cv2.FILLED)

                cv2.rectangle(img, (50, 150), (85, 400), (0, 255, 0), 3)
                cv2.rectangle(img, (50, int(volBar)), (85, 400), (0, 255, 0), cv2.FILLED)
                cv2.putText(img, f'VolPer: {int(volPer)} %', (40, 450), cv2.FONT_HERSHEY_PLAIN, 1, (0, 255, 0), 3)

                cTime = time.time()
                fps = 1 / (cTime - pTime) if cTime != pTime else 0
                pTime = cTime

                img = cv2.flip(img, 1)
                cv2.putText(img, f'FPS: {int(fps)}', (40, 50), cv2.FONT_HERSHEY_PLAIN, 1, (255, 0, 0), 3)
                cv2.imshow(win_name, img)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
        finally:
            cap.release()
            cv2.destroyWindow(win_name)
            self.active_mode = None


# Single shared instance used by command_router.py and Jarvis.py
camera_manager = CameraFeatureManager()
