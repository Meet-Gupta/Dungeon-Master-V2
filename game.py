import pygame
import random
import time
import os

LANES = 4

class Player:
    def __init__(self, w, h, sprite=None):
        self.w = w
        self.h = h
        self.lane = 1
        self.x = 0
        self.y = 0
        # player bigger now (relative to others)
        # self.size = 140
        self.player_width = 120  # Or whatever width you want
        self.player_height = 150 # This is now taller
        self.color = (50,200,50)
        self.lives = 3
        self.score = 0
        self.sprite = sprite
        self.update_pos()

    def update_pos(self):
        lane_w = self.w / LANES
        cx = int(lane_w * (self.lane + 0.5))
        self.x = cx
        self.y = self.h - 120

    def move_left(self):
        if self.lane>0:
            self.lane -= 1
            self.update_pos()

    def move_right(self):
        if self.lane<LANES-1:
            self.lane += 1
            self.update_pos()
    
    def set_lane(self, new_lane):
        """Directly sets the player's lane."""
        if 0 <= new_lane < LANES:
            self.lane = new_lane
            self.update_pos()

class Entity:
    def __init__(self, lane, y, typ):
        self.lane = lane
        self.y = y
        self.typ = typ
        # other entities slightly smaller than player
        self.size = 90
        self.speed = 180
        self.dead = False
        self.ttl = None

    def update(self, dt):
        if self.ttl is not None:
            self.ttl -= dt
            if self.ttl <= 0:
                self.dead = True
        else:
            self.y += self.speed * dt

class Game:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.speed_factor = 0.7
        self.player = None
        self.entities = []
        self.spawn_t = 0
        # a bit slower spawn to account for larger visuals
        self.spawn_interval = 1.2
        self.font = pygame.font.SysFont('Arial', 28)   # bigger HUD font
        self.over = False
        self.last_shot = 0
        self.shot_cool = 0.25
        assets_dir = os.path.join(os.path.dirname(__file__), "assets")
        os.makedirs(assets_dir, exist_ok=True)
        self.sprites = {}

        # ICON sizing for resume/restart (same size, ample spacing)
        self.resume_restart_icon_size = 88
        self.resume_restart_gap = 64

        # background support: try several filenames
                # --- ROBUST BACKGROUND LOADER (debug-friendly) ---
        self.background = None
        self.background_raw = None
        try:
            assets_list = os.listdir(assets_dir)
        except Exception as ex:
            assets_list = []
            print(f"[Game] Could not list assets dir ({assets_dir}): {ex}")

        print(f"[Game] assets_dir = {os.path.abspath(assets_dir)}")
        print(f"[Game] files in assets: {assets_list}")

        bg_candidates = [f for f in assets_list
                         if f.lower().startswith("background") and
                            any(f.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".bmp"))]

        if not bg_candidates:
            print(f"[Game] No background file found (expected names like 'background.png' or 'background_space.png').")
            self.background_raw = None
        else:
            bg_path = os.path.join(assets_dir, bg_candidates[0])
            try:
                print(f"[Game] Attempting to load background: {bg_path}")
                # use convert() for faster blitting (no alpha)
                self.background_raw = pygame.image.load(bg_path).convert()
                print(f"[Game] Loaded background successfully: {bg_candidates[0]}")
            except Exception as ex:
                print(f"[Game] Failed to load background '{bg_path}': {ex}")
                self.background_raw = None

        # scale if loaded
        if getattr(self, "background_raw", None) is not None:
            try:
                self.background = pygame.transform.smoothscale(self.background_raw, (self.w, self.h))
                print(f"[Game] Background scaled to {self.w}x{self.h}")
            except Exception as ex:
                print(f"[Game] Failed to scale background: {ex}")
                self.background = None
        else:
            self.background = None
        # --- end robust loader ---

        for name in ("coin","bomb","skeleton","life","bullet","effect","player","resume","restart"):
            path = os.path.join(assets_dir, f"{name}.png")
            if os.path.exists(path):
                try:
                    img = pygame.image.load(path).convert_alpha()
                    # player slightly larger, resume/restart use same icon size, others default
                    if name == "player":
                        target = 96
                    elif name in ("resume","restart"):
                        target = self.resume_restart_icon_size
                    # --- MODIFIED: Increased bullet/fireball sprite size ---
                    elif name == "bullet":
                        target = 64 # Was 28
                    # --- End Modification ---
                    else:
                        target = 64
                    self.sprites[name] = pygame.transform.smoothscale(img, (target,target))
                except Exception:
                    self.sprites[name] = None
            else:
                self.sprites[name] = None

        # create scaled background if raw loaded
        if getattr(self, "background_raw", None) is not None:
            try:
                self.background = pygame.transform.smoothscale(self.background_raw, (self.w, self.h))
            except Exception:
                self.background = None
        else:
            self.background = None

        self.player = Player(w,h, sprite=self.sprites.get("player"))

    def reset(self):
        self.player = Player(self.w, self.h, sprite=self.sprites.get("player"))
        self.entities = []
        self.spawn_t = 0
        self.over = False
        self.last_shot = 0

    def handle_gesture(self, g):
        # This function is no longer used for winks, but kept for keyboard
        if g == "wink_left":
            self.player.move_left()
        if g == "wink_right":
            self.player.move_right()
        if g == "restart":
            self.reset()

    def shoot(self):
        now = time.time()
        if now - self.last_shot < self.shot_cool:
            return
        self.last_shot = now
        # b = Entity(self.player.lane, self.player.y - int(self.player.size*0.4), "bullet")
        b = Entity(self.player.lane, self.player.y - int(self.player.player_height*0.4), "bullet")
        b.speed = -420 * self.speed_factor
        # --- MODIFIED: Increased bullet/fireball entity size ---
        b.size = 64 # Was 22
        # --- End Modification ---
        self.entities.append(b)

    def spawn_effect(self, lane, y):
        e = Entity(lane, y, "effect")
        e.ttl = 0.25
        e.size = 64
        self.entities.append(e)

    def update(self, dt):
        if self.over:
            return
        self.spawn_t += dt
        if self.spawn_t > self.spawn_interval:
            self.spawn_t = 0
            r = random.random()
            lane = random.randrange(0, LANES)
            # --- MODIFIED: changed spawn probabilities ---
            # skeleton 60% | life 10% | bomb 20% | coin 10%
            if r < 0.60:
                typ = "skeleton"
            elif r < 0.70:
                typ = "life"
            elif r < 0.90:
                typ = "bomb"
            else:
                typ = "coin"
            # --- End Modification ---
            ent = Entity(lane, -50, typ)
            # scale speeds and sizes by factor (keeping them smaller than player)
            if typ == "bomb":
                ent.speed = 300 * self.speed_factor
                ent.size = 96
            elif typ == "coin":
                ent.speed = 160 * self.speed_factor
                ent.size = 56
            elif typ == "skeleton":
                ent.speed = 200 * self.speed_factor
                ent.size = 82
            elif typ == "life":
                ent.speed = 140 * self.speed_factor
                ent.size = 64
            self.entities.append(ent)

        for e in self.entities:
            e.update(dt)

        # bullets vs skeletons
        bullets = [e for e in self.entities if e.typ == "bullet" and not e.dead]
        skeletons = [e for e in self.entities if e.typ == "skeleton" and not e.dead]
        for b in bullets:
            for s in skeletons:
                # collision tolerance increased with larger visuals
                if b.lane == s.lane and abs(b.y - s.y) < 70:
                    s.dead = True
                    b.dead = True
                    self.player.score += 5
                    self.spawn_effect(s.lane, s.y)
                    break

        # player collisions
        for e in list(self.entities):
            if e.dead:
                continue
            if e.ttl is not None:
                continue
            # increase collision threshold proportional to player size
            collision_thresh = int(self.player.player_height * 0.45)
            # collision_thresh = int(self.player.size * 0.45)
            if abs(e.y - self.player.y) < collision_thresh and e.lane == self.player.lane:
                if e.typ == "coin":
                    self.player.score += 1
                    e.dead = True
                elif e.typ == "skeleton":
                    self.player.lives -= 1
                    e.dead = True
                elif e.typ == "bomb":
                    # --- MODIFIED: bombs subtract two lives ---
                    self.player.lives -= 2
                    e.dead = True
                elif e.typ == "life":
                    self.player.lives += 1
                    e.dead = True

        # prune
        max_offscreen = self.h + 400
        self.entities = [e for e in self.entities if (e.y < max_offscreen and not e.dead) or (e.ttl is not None and not e.dead)]

        if self.player.lives <= 0:
            self.over = True

    def draw(self, surf, paused=False):
        # draw background image if available, otherwise default fill
        if self.background is not None:
            try:
                surf.blit(self.background, (0,0))
            except Exception:
                surf.fill((210,180,140))  # fallback
        else:
            surf.fill((210,180,140))  # tan/light-brown

        lane_w = self.w / LANES

        # Draw translucent lane panels so background remains visible
        lane_overlay_alpha = 100  # 0..255, reduce to see more background
        lane_color = (200,170,120, lane_overlay_alpha)
        for i in range(LANES):
            x = int(i * lane_w)
            # create a per-lane surface with alpha and blit it
            overlay = pygame.Surface((int(lane_w), self.h), pygame.SRCALPHA)
            overlay.fill(lane_color)
            surf.blit(overlay, (x, 0))
            # draw separator line on top (opaque)
            pygame.draw.line(surf, (120,90,60), (x,0),(x,self.h),3)

        # draw entities
        for e in self.entities:
            ex = int((e.lane + 0.5) * lane_w)
            ey = int(e.y)
            sprite = self.sprites.get(e.typ)
            if sprite:
                rect = sprite.get_rect(center=(ex, ey))
                surf.blit(sprite, rect)
            else:
                if e.typ == "coin":
                    pygame.draw.circle(surf, (255,215,0), (ex,ey), max(10, e.size//2))
                elif e.typ == "skeleton":
                    pygame.draw.rect(surf, (140,40,40), (ex - e.size//2, ey - e.size//2, e.size, e.size))
                elif e.typ == "bomb":
                    pygame.draw.circle(surf, (80,80,80), (ex,ey), max(14, e.size//2))
                elif e.typ == "life":
                    pygame.draw.circle(surf, (255,100,100), (ex,ey), max(10, e.size//2))
                elif e.typ == "bullet":
                    pygame.draw.circle(surf, (255, 100, 0), (ex, ey), max(10, e.size // 2))
                elif e.typ == "effect":
                    # fade effect by ttl (assumes ttl starts at 0.25)
                    max_ttl = 0.25
                    remaining = max(0.0, e.ttl) if e.ttl is not None else 0.0
                    alpha = int(max(0, min(255, (remaining / max_ttl) * 255)))
                    size = max(4, e.size // 2)
                    surf_e = pygame.Surface((size*4, size*4), pygame.SRCALPHA)
                    pygame.draw.circle(surf_e, (255,200,80, alpha), (size*2, size*2), size)
                    surf.blit(surf_e, (ex - size*2, ey - size*2))
                else:
                    pygame.draw.circle(surf, (100,100,100), (ex,ey), e.size//2)

        # draw player (use sprite if present)
        if self.player.sprite:
            scaled_sprite = pygame.transform.smoothscale(
                self.player.sprite, 
                (self.player.player_width, self.player.player_height)
            )
            rect = scaled_sprite.get_rect(center=(self.player.x, self.player.y))
            surf.blit(scaled_sprite, rect)
        else:
            pygame.draw.rect(
                surf, 
                self.player.color, 
                (self.player.x - self.player.player_width//2, 
                 self.player.y - self.player.player_height//2, 
                 self.player.player_width, 
                 self.player.player_height), 
                border_radius=8
            )

        # HUD (bigger)
        text = self.font.render(f"Score: {self.player.score}   Lives: {self.player.lives}", True, (20,20,20))
        surf.blit(text, (18,18))

        # paused overlay with resume/restart icons and text below
        if paused:
            overlay = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
            overlay.fill((0,0,0,160))
            surf.blit(overlay, (0,0))

            fo = pygame.font.SysFont('Arial', 48)
            t = fo.render("PAUSED", True, (255,255,255))
            surf.blit(t, (self.w//2 - t.get_width()//2, self.h//2 - 160))

            # draw resume/restart icons centered with equal size and comfortable spacing
            res_sprite = self.sprites.get("resume")
            rr_sprite = self.sprites.get("restart")
            icon_w = self.resume_restart_icon_size
            gap = self.resume_restart_gap
            icon_y = self.h//2 - 20
            total_w = icon_w * 2 + gap
            start_x = self.w//2 - total_w//2

            # resume (left)
            left_icon_x = start_x + icon_w//2
            if res_sprite:
                rrect = res_sprite.get_rect(center=(left_icon_x, icon_y))
                surf.blit(res_sprite, rrect)
            else:
                pygame.draw.rect(surf, (80,200,80), (start_x, icon_y - icon_w//2, icon_w, icon_w), border_radius=12)
            draw_text = pygame.font.SysFont('Arial', 20)
            
            # --- MODIFIED TEXT ---
            resume_text = draw_text.render("Double Blink", True, (255,255,255))
            surf.blit(resume_text, (left_icon_x - resume_text.get_width()//2, icon_y + icon_w//2 + 8))

            # restart (right)
            right_icon_x = start_x + icon_w + gap + icon_w//2
            if rr_sprite:
                rrect2 = rr_sprite.get_rect(center=(right_icon_x, icon_y))
                surf.blit(rr_sprite, rrect2)
            else:
                pygame.draw.rect(surf, (200,80,80), (start_x + icon_w + gap, icon_y - icon_w//2, icon_w, icon_w), border_radius=12)
            
            # --- MODIFIED TEXT ---
            restart_text = draw_text.render("Hold Fist", True, (255,255,255))
            surf.blit(restart_text, (right_icon_x - restart_text.get_width()//2, icon_y + icon_w//2 + 8))

        # game over screen: show fist to restart and optional icon
        if self.over:
            fo = pygame.font.SysFont('Arial', 64)
            t = fo.render("GAME OVER", True, (180,30,30))
            surf.blit(t, (self.w//2 - t.get_width()//2, self.h//2 - t.get_height()//2 - 80))
            small = pygame.font.SysFont('Arial', 28)
            
            # --- MODIFIED TEXT ---
            hint = small.render("Hold Fist to Restart", True, (220,220,220))
            surf.blit(hint, (self.w//2 - hint.get_width()//2, self.h//2 + 10))
            rr_sprite = self.sprites.get("restart")
            if rr_sprite:
                rrect = rr_sprite.get_rect(center=(self.w//2, self.h//2 + 100))
                surf.blit(rr_sprite, rrect)