import mediapipe as mp
import cv2
import numpy as np
import time
from collections import deque
import json
import os

mp_face = mp.solutions.face_mesh
mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils

RIGHT_EYE = [33,160,158,133,153,144]
LEFT_EYE = [362,385,387,263,373,380]
CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")

def _dist(a,b):
    return np.linalg.norm(np.array(a)-np.array(b))

class BlinkDetector:
    def __init__(self):
        self.face_mesh = mp_face.FaceMesh(static_image_mode=False, max_num_faces=1, refine_landmarks=True, min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self.hands = mp_hands.Hands(static_image_mode=False, max_num_hands=1, min_detection_confidence=0.5, min_tracking_confidence=0.5)
        self.fist_frames = 0
        self.index_frames = 0
        self.last_selected_lane = -1
        
        self.closed_thresh = 0.22
        self.open_thresh = 0.28
        self.short_min = 2
        self.short_max = 9
        self.long_frames = 15
        self.dbl_interval = 0.60
        self.both_closed_frames = 0
        self.left_closed_frames = 0
        self.right_closed_frames = 0
        self.last_blink_time = 0
        self.last_event_time = 0
        self.event_cool = 0.15 # Cooldown to prevent spam
        self.recent_ears = deque(maxlen=10)
        self.last_ear = None

        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r") as f:
                    cfg = json.load(f)
                    if "closed_thresh" in cfg:
                        self.closed_thresh = cfg["closed_thresh"]
                    if "dbl_interval" in cfg:
                        self.dbl_interval = cfg["dbl_interval"]
            except Exception:
                pass

    def save_config(self):
        cfg = {"closed_thresh": self.closed_thresh, "dbl_interval": self.dbl_interval}
        try:
            with open(CONFIG_PATH, "w") as f:
                json.dump(cfg, f, indent=2)
        except Exception:
            pass

    def set_thresholds(self, closed_thresh, dbl_interval=None):
        self.closed_thresh = closed_thresh
        if dbl_interval is not None:
            self.dbl_interval = dbl_interval
        self.save_config()

    def _eye_ear(self, lm, inds, w, h):
        pts = []
        for i in inds:
            x = int(lm[i].x * w)
            y = int(lm[i].y * h)
            pts.append((x,y))
        p1,p2,p3,p4,p5,p6 = pts
        denom = (2.0 * _dist(p1,p4) + 1e-9)
        ear = (_dist(p2,p6) + _dist(p3,p5)) / denom
        return ear, pts

    def process(self, frame):
        h,w = frame.shape[:2]
        img_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = self.face_mesh.process(img_rgb)
        hand_results = self.hands.process(img_rgb)

        events = []
        vis = frame.copy()
        self.last_ear = None
        now = time.time()

        if res.multi_face_landmarks:
            lm = res.multi_face_landmarks[0].landmark
            ear_r, pts_r = self._eye_ear(lm, RIGHT_EYE, w, h)
            ear_l, pts_l = self._eye_ear(lm, LEFT_EYE, w, h)
            ear = (ear_r + ear_l) / 2.0
            self.last_ear = ear
            self.recent_ears.append(ear)
            for (x,y) in pts_r:
                cv2.circle(vis,(x,y),1,(0,255,0),-1)
            for (x,y) in pts_l:
                cv2.circle(vis,(x,y),1,(0,255,0),-1)
            
            r_closed = ear_r < self.closed_thresh
            l_closed = ear_l < self.closed_thresh
            both_closed = r_closed and l_closed
            if both_closed:
                self.both_closed_frames += 1
            else:
                if self.both_closed_frames>0:
                    n = self.both_closed_frames
                    self.both_closed_frames = 0
                    if self.short_min <= n <= self.short_max:
                        if now - self.last_blink_time <= self.dbl_interval:
                            if now - self.last_event_time > self.event_cool:
                                events.append("blink_double")
                                self.last_event_time = now
                            self.last_blink_time = 0
                        else:
                            if now - self.last_event_time > self.event_cool:
                                events.append("blink_single")
                                self.last_event_time = now
                            self.last_blink_time = now
                    elif n > self.long_frames:
                        if now - self.last_event_time > self.event_cool:
                            events.append("blink_long")
                            self.last_event_time = now
                
                self.left_closed_frames = 0
                self.right_closed_frames = 0

            if len(self.recent_ears)==self.recent_ears.maxlen:
                avg = sum(self.recent_ears)/len(self.recent_ears)

        # --- Hand Gesture Logic ---
        hand_lm = None
        if hand_results.multi_hand_landmarks:
            hand_lm = hand_results.multi_hand_landmarks[0].landmark
            mp_drawing.draw_landmarks(vis, hand_results.multi_hand_landmarks[0], mp_hands.HAND_CONNECTIONS)

        num_lanes = 4 # From game.py
        lane_w = w / num_lanes
        
        # Draw lane guides on camera feed (always)
        for i in range(num_lanes):
            cx = int((i + 0.5) * lane_w)
            cv2.putText(vis, str(i), (cx - 10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 0), 3)
            if i > 0:
                cv2.line(vis, (int(i * lane_w), h - 50), (int(i * lane_w), h), (255, 255, 0), 2)
        
        is_fist = False
        is_index_up = False
        
        if hand_lm:
            # Tip landmarks
            tips = [hand_lm[8], hand_lm[12], hand_lm[16], hand_lm[20]]
            # MCP landmarks (knuckles) - More stable for fist detection
            mcps = [hand_lm[5], hand_lm[9], hand_lm[13], hand_lm[17]]
            
            # --- MODIFIED: More robust fist detection ---
            # Check if all 4 finger tips are below their knuckles
            is_fist = all(tip.y > mcp.y for tip, mcp in zip(tips, mcps))
            
            # Check if index is up (tip Y < pip Y) and others are down
            is_index_up = (
                hand_lm[8].y < hand_lm[6].y and  # Index tip above PIP
                hand_lm[12].y > hand_lm[10].y and # Middle tip below PIP
                hand_lm[16].y > hand_lm[14].y and # Ring tip below PIP
                hand_lm[20].y > hand_lm[18].y  # Pinky tip below PIP
            )

        # --- MODIFIED: Handle fist logic (Fires *while* holding) ---
        if is_fist:
            self.fist_frames += 1
            # Fire event on the 3rd consecutive frame to confirm
            if self.fist_frames == 3: 
                if now - self.last_event_time > self.event_cool:
                    events.append("fist")
                    self.last_event_time = now
        else:
            self.fist_frames = 0 # Reset when not a fist
            
        # --- MODIFIED: Handle index finger logic (Fires for each *new* lane) ---
        if is_index_up:
            index_x = hand_lm[8].x
            selected_lane = int(index_x * num_lanes)
            
            # Highlight selected lane
            cx = int((selected_lane + 0.5) * lane_w)
            cv2.putText(vis, str(selected_lane), (cx - 10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 3) # Highlight color
            
            # Check if this is a NEW lane selection
            if selected_lane != self.last_selected_lane:
                self.index_frames = 1 # Start counting for this new lane
                self.last_selected_lane = selected_lane
            else:
                self.index_frames += 1 # Continue counting for the same lane
                
            # Fire event on the 3rd consecutive frame *in the same lane*
            # This prevents flickering and confirms the choice
            if self.index_frames == 3: 
                if now - self.last_event_time > self.event_cool:
                    events.append(f"select_lane_{selected_lane}")
                    self.last_event_time = now
                    
        else:
            # Not pointing
            self.index_frames = 0
            self.last_selected_lane = -1
        # --- END MODIFICATIONS ---

        return events, vis