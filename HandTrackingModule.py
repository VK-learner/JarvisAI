import cv2
import mediapipe as mp
import math
import os
import time

BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
VisionRunningMode = mp.tasks.vision.RunningMode


class handDetector:
    def __init__(self, mode=False, maxHands=2, detectionCon=0.5, trackCon=0.5, modelPath="hand_landmarker.task"):
        if not os.path.exists(modelPath):
            raise FileNotFoundError(
                f"Model file '{modelPath}' not found. Download it using:\n"
                "curl -O https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
            )

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=modelPath),
            running_mode=VisionRunningMode.VIDEO,
            num_hands=maxHands,
            min_hand_detection_confidence=float(detectionCon),
            min_hand_presence_confidence=float(trackCon)
        )
        self.landmarker = HandLandmarker.create_from_options(options)
        self.tipIds = [4, 8, 12, 16, 20]
        self.lmList = []
        self.results = None
        self._start_time = None

    def findHands(self, img, draw=True):
        if self._start_time is None:
            self._start_time = time.time()
        timestamp_ms = int((time.time() - self._start_time) * 1000)

        imgRGB = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=imgRGB)
        self.results = self.landmarker.detect_for_video(mp_image, timestamp_ms)

        if draw and self.results.hand_landmarks:
            h, w, _ = img.shape
            # Connections indices for MediaPipe hand landmarks
            connections = [
                (0, 1), (1, 2), (2, 3), (3, 4),
                (0, 5), (5, 6), (6, 7), (7, 8),
                (5, 9), (9, 10), (10, 11), (11, 12),
                (9, 13), (13, 14), (14, 15), (15, 16),
                (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)
            ]
            for hand_landmarks in self.results.hand_landmarks:
                for p1, p2 in connections:
                    x1, y1 = int(hand_landmarks[p1].x * w), int(hand_landmarks[p1].y * h)
                    x2, y2 = int(hand_landmarks[p2].x * w), int(hand_landmarks[p2].y * h)
                    cv2.line(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                for lm in hand_landmarks:
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    cv2.circle(img, (cx, cy), 5, (255, 0, 255), cv2.FILLED)
        return img

    def getHandsData(self, img):
        """Returns a list of dicts, one per detected hand:
        {'lmList': [[id,x,y],...], 'bbox': [xmin,ymin,xmax,ymax],
         'label': 'Left'/'Right', 'fingers': [thumb,index,middle,ring,pinky]}
        Works for however many hands are detected (up to maxHands)."""
        hands_data = []
        if self.results and self.results.hand_landmarks:
            h, w, _ = img.shape
            for idx, hand_landmarks in enumerate(self.results.hand_landmarks):
                lmList = []
                xList, yList = [], []
                for id, lm in enumerate(hand_landmarks):
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    lmList.append([id, cx, cy])
                    xList.append(cx)
                    yList.append(cy)
                bbox = [min(xList), min(yList), max(xList), max(yList)] if xList else []

                label = "Right"
                if self.results.handedness and idx < len(self.results.handedness):
                    label = self.results.handedness[idx][0].category_name

                hands_data.append({
                    "lmList": lmList,
                    "bbox": bbox,
                    "label": label,
                    "fingers": self._fingersUpForList(lmList)
                })
        return hands_data

    def _fingersUpForList(self, lmList):
        fingers = []
        if len(lmList) == 0:
            return fingers
        if lmList[self.tipIds[0]][1] < lmList[self.tipIds[0] - 1][1]:
            fingers.append(1)
        else:
            fingers.append(0)
        for id in range(1, 5):
            if lmList[self.tipIds[id]][2] < lmList[self.tipIds[id] - 2][2]:
                fingers.append(1)
            else:
                fingers.append(0)
        return fingers

    def distanceBetween(self, lmList, p1, p2):
        x1, y1 = lmList[p1][1:]
        x2, y2 = lmList[p2][1:]
        length = math.hypot(x2 - x1, y2 - y1)
        return length, (x1, y1, x2, y2, (x1 + x2) // 2, (y1 + y2) // 2)

    def findPosition(self, img, handNo=0, draw=True):
        xList = []
        yList = []
        bbox = []
        self.lmList = []

        if self.results and self.results.hand_landmarks:
            if handNo < len(self.results.hand_landmarks):
                myHand = self.results.hand_landmarks[handNo]
                h, w, _ = img.shape
                for id, lm in enumerate(myHand):
                    cx, cy = int(lm.x * w), int(lm.y * h)
                    xList.append(cx)
                    yList.append(cy)
                    self.lmList.append([id, cx, cy])
                    if draw:
                        cv2.circle(img, (cx, cy), 5, (255, 0, 255), cv2.FILLED)

                if xList and yList:
                    xmin, xmax = min(xList), max(xList)
                    ymin, ymax = min(yList), max(yList)
                    bbox = [xmin, ymin, xmax, ymax]

                    if draw:
                        cv2.rectangle(img, (xmin - 20, ymin - 20), (xmax + 20, ymax + 20), (0, 255, 0), 2)

        return self.lmList, bbox

    def fingersUp(self):
        fingers = []
        if len(self.lmList) == 0:
            return fingers

        # Thumb
        if self.lmList[self.tipIds[0]][1] < self.lmList[self.tipIds[0] - 1][1]:
            fingers.append(1)
        else:
            fingers.append(0)

        # 4 Fingers
        for id in range(1, 5):
            if self.lmList[self.tipIds[id]][2] < self.lmList[self.tipIds[id] - 2][2]:
                fingers.append(1)
            else:
                fingers.append(0)

        return fingers

    def findDistance(self, p1, p2, img, draw=True, r=15, t=3):
        x1, y1 = self.lmList[p1][1:]
        x2, y2 = self.lmList[p2][1:]
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2

        if draw:
            cv2.line(img, (x1, y1), (x2, y2), (255, 0, 255), t)
            cv2.circle(img, (x1, y1), r, (255, 0, 255), cv2.FILLED)
            cv2.circle(img, (x2, y2), r, (255, 0, 255), cv2.FILLED)
            cv2.circle(img, (cx, cy), r, (0, 0, 255), cv2.FILLED)

        length = math.hypot(x2 - x1, y2 - y1)
        return length, img, [x1, y1, x2, y2, cx, cy]