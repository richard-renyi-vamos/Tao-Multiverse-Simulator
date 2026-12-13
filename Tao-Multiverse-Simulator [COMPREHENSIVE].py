import ast
import os
import zipfile

game_code = '''#!/usr/bin/env python3
"""
TAO: MULTIVERSE SIMULATOR 3D
A playable 3D Taoist Multiverse & Bagua Qi-Balancing Game built with Pygame.
Zero external assets required - compiles cleanly into a standalone .exe via PyInstaller.
"""

import math
import random
import sys
import pygame

# ---------------------------------------------------------------------------
# Configuration & Color Palette
# ---------------------------------------------------------------------------
WIDTH, HEIGHT = 1280, 760
FPS = 60

BG_DEEP = (6, 9, 20)
YANG_GOLD = (255, 204, 92)
YANG_CORE = (255, 240, 190)
YIN_CYAN = (72, 219, 251)
YIN_DEEP = (24, 52, 110)
JADE_GREEN = (68, 230, 165)
TEXT_LIGHT = (235, 242, 255)
TEXT_MUTED = (145, 165, 198)
PANEL_BG = (12, 18, 36, 210)
PANEL_BORDER = (70, 115, 175)

# Bagua (Pakua) Trigrams: (Name, English, Element, Lines from bottom to top: 1=Yang solid, 0=Yin broken)
BAGUA_DATA = [
    ("Qian", "Heaven", "Metal", (1, 1, 1)),
    ("Dui",  "Lake",   "Metal", (1, 1, 0)),
    ("Li",   "Fire",   "Fire",  (1, 0, 1)),
    ("Zhen", "Thunder","Wood",  (1, 0, 0)),
    ("Xun",  "Wind",   "Wood",  (0, 1, 1)),
    ("Kan",  "Water",  "Water", (0, 1, 0)),
    ("Gen",  "Mountain","Earth",(0, 0, 1)),
    ("Kun",  "Earth",  "Earth", (0, 0, 0)),
]


# ---------------------------------------------------------------------------
# 3D Math Helpers
# ---------------------------------------------------------------------------
def rotate_point(x, y, z, yaw, pitch):
    """Rotate 3D point around Y (yaw) then X (pitch)."""
    cy, sy = math.cos(yaw), math.sin(yaw)
    x1 = x * cy - z * sy
    z1 = x * sy + z * cy

    cp, sp = math.cos(pitch), math.sin(pitch)
    y2 = y * cp - z1 * sp
    z2 = y * sp + z1 * cp
    return x1, y2, z2


def project_point(x, y, z, cam_dist, fov=680.0):
    """Project 3D camera-space coordinates onto 2D screen."""
    z_cam = z + cam_dist
    if z_cam <= 15.0:
        return None
    scale = fov / z_cam
    sx = WIDTH * 0.5 + x * scale
    sy = HEIGHT * 0.52 - y * scale
    return sx, sy, scale, z_cam


# ---------------------------------------------------------------------------
# Universe Sector Entity
# ---------------------------------------------------------------------------
class UniverseSector:
    def __init__(self, index, name, subtitle, element, trigram_lines):
        self.index = index
        self.name = name
        self.subtitle = subtitle
        self.element = element
        self.trigram_lines = trigram_lines
        self.base_angle = (2.0 * math.pi * index) / 8.0
        self.orbit_radius = 230.0
        self.vertical_phase = index * 0.85
        # Balance ranges from 0.0 (Pure Yin) to 1.0 (Pure Yang); 0.50 is Harmony
        self.balance = random.uniform(0.25, 0.75)
        self.drift_speed = random.choice([-1, 1]) * random.uniform(0.015, 0.032)
        self.pulse_timer = 0.0
        self.screen_pos = None
        self.screen_radius = 20.0

    @property
    def harmony(self):
        return max(0.0, 1.0 - abs(self.balance - 0.5) * 2.0)

    @property
    def state_label(self):
        if abs(self.balance - 0.5) <= 0.08:
            return "HARMONIZED"
        return "YANG SURGE" if self.balance > 0.5 else "YIN SURGE"

    def update(self, dt, tier):
        self.balance += self.drift_speed * (1.0 + 0.18 * (tier - 1)) * dt
        if self.balance >= 0.96:
            self.balance = 0.96
            self.drift_speed = -abs(self.drift_speed)
        elif self.balance <= 0.04:
            self.balance = 0.04
            self.drift_speed = abs(self.drift_speed)

        if random.random() < 0.008 * tier:
            self.drift_speed *= -1

        if self.pulse_timer > 0:
            self.pulse_timer = max(0.0, self.pulse_timer - dt)

    def apply_yin(self, amount=0.12):
        self.balance = max(0.02, self.balance - amount)
        self.pulse_timer = 0.45

    def apply_yang(self, amount=0.12):
        self.balance = min(0.98, self.balance + amount)
        self.pulse_timer = 0.45

    def harmonize(self):
        self.balance += (0.5 - self.balance) * 0.65
        self.pulse_timer = 0.65


# ---------------------------------------------------------------------------
# Main Simulator Class
# ---------------------------------------------------------------------------
class TaoMultiverseSimulator:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("TAO: Multiverse Simulator 3D")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()

        self.font_title = pygame.font.SysFont("segoeui", 24, bold=True)
        self.font_sub = pygame.font.SysFont("segoeui", 15, bold=True)
        self.font_body = pygame.font.SysFont("consolas", 14)
        self.font_small = pygame.font.SysFont("consolas", 12)

        # Camera state
        self.yaw = 0.35
        self.pitch = 0.42
        self.cam_dist = 560.0
        self.dragging = False
        self.last_mouse = (0, 0)

        # Simulation state
        self.time = 0.0
        self.tier = 1
        self.selected_idx = 0
        self.burst_flash = 0.0
        self.status_banner = "Use [Z] Yin Pulse or [X] Yang Pulse to balance each Bagua Sector to 50%."

        # Starfield in 3D sphere
        self.stars = []
        for _ in range(360):
            theta = random.uniform(0, 2 * math.pi)
            phi = math.acos(random.uniform(-1, 1))
            r = random.uniform(650, 1250)
            sx = r * math.sin(phi) * math.cos(theta)
            sy = r * math.cos(phi)
            sz = r * math.sin(phi) * math.sin(theta)
            brightness = random.randint(110, 255)
            self.stars.append((sx, sy, sz, brightness))

        # Qi stream particles
        self.qi_particles = [
            {
                "sector": i % 8,
                "t": random.random(),
                "speed": random.uniform(0.25, 0.55),
                "is_yang": (i % 2 == 0),
            }
            for i in range(96)
        ]

        self.sectors = [
            UniverseSector(i, name, sub, elem, lines)
            for i, (name, sub, elem, lines) in enumerate(BAGUA_DATA)
        ]

    @property
    def overall_harmony(self):
        return sum(s.harmony for s in self.sectors) / len(self.sectors)

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    self.dragging = True
                    self.last_mouse = event.pos
                    self.try_select_universe(event.pos)
                elif event.button == 4:
                    self.cam_dist = max(310.0, self.cam_dist - 32.0)
                elif event.button == 5:
                    self.cam_dist = min(980.0, self.cam_dist + 32.0)

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    self.dragging = False

            elif event.type == pygame.MOUSEMOTION and self.dragging:
                mx, my = event.pos
                dx = mx - self.last_mouse[0]
                dy = my - self.last_mouse[1]
                self.yaw += dx * 0.0065
                self.pitch = max(-1.35, min(1.35, self.pitch + dy * 0.0065))
                self.last_mouse = (mx, my)

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return False
                elif pygame.K_1 <= event.key <= pygame.K_8:
                    self.selected_idx = event.key - pygame.K_1
                elif event.key == pygame.K_z:
                    sec = self.sectors[self.selected_idx]
                    sec.apply_yin(0.12)
                    self.status_banner = f"Channeled YIN Pulse into {sec.name} ({sec.subtitle})."
                elif event.key == pygame.K_x:
                    sec = self.sectors[self.selected_idx]
                    sec.apply_yang(0.12)
                    self.status_banner = f"Channeled YANG Pulse into {sec.name} ({sec.subtitle})."
                elif event.key == pygame.K_c or event.key == pygame.K_SPACE:
                    sec = self.sectors[self.selected_idx]
                    sec.harmonize()
                    self.status_banner = f"Wu Xing Equilibrium applied to {sec.name}!"
                elif event.key == pygame.K_b:
                    if self.overall_harmony >= 0.85:
                        self.tier += 1
                        self.burst_flash = 1.0
                        for s in self.sectors:
                            s.balance = random.uniform(0.18, 0.82)
                        self.status_banner = f"ASCENDED TO WUJI MULTIVERSE TIER {self.tier}!"
                    else:
                        self.status_banner = "Reach 85%+ Total Qi Resonance to trigger Cosmic Burst [B]!"
                elif event.key == pygame.K_r:
                    self.yaw, self.pitch, self.cam_dist = 0.35, 0.42, 560.0

        keys = pygame.key.get_pressed()
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            self.yaw -= 0.022
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            self.yaw += 0.022
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            self.pitch = min(1.35, self.pitch + 0.018)
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            self.pitch = max(-1.35, self.pitch - 0.018)
        if keys[pygame.K_q]:
            self.cam_dist = max(310.0, self.cam_dist - 6.0)
        if keys[pygame.K_e]:
            self.cam_dist = min(980.0, self.cam_dist + 6.0)

        return True

    def try_select_universe(self, mouse_pos):
        mx, my = mouse_pos
        best_idx = None
        best_dist = 9999.0
        for sec in self.sectors:
            if sec.screen_pos:
                sx, sy = sec.screen_pos
                d = math.hypot(mx - sx, my - sy)
                if d <= max(24.0, sec.screen_radius + 10.0) and d < best_dist:
                    best_dist = d
                    best_idx = sec.index
        if best_idx is not None:
            self.selected_idx = best_idx

    def update(self, dt):
        self.time += dt
        if self.burst_flash > 0:
            self.burst_flash = max(0.0, self.burst_flash - dt * 1.4)

        for sec in self.sectors:
            sec.update(dt, self.tier)

        for p in self.qi_particles:
            p["t"] = (p["t"] + p["speed"] * dt) % 1.0

    # -----------------------------------------------------------------------
    # 3D Rendering Routines
    # -----------------------------------------------------------------------
    def draw_starfield(self):
        for sx, sy, sz, b in self.stars:
            rx, ry, rz = rotate_point(sx, sy, sz, self.yaw * 0.4, self.pitch * 0.4)
            proj = project_point(rx, ry, rz, self.cam_dist, fov=680.0)
            if proj:
                px, py, _, _ = proj
                if 0 <= px < WIDTH and 0 <= py < HEIGHT:
                    self.screen.set_at((int(px), int(py)), (b, b, min(255, b + 20)))

    def draw_bagua_ring_and_trigrams(self):
        # Octagonal Bagua temple ring in XZ plane
        ring_r = 148.0
        pts_2d = []
        for i in range(8):
            ang = (2.0 * math.pi * i) / 8.0 + math.pi / 8.0 + self.time * 0.08
            x = ring_r * math.cos(ang)
            z = ring_r * math.sin(ang)
            rx, ry, rz = rotate_point(x, 0.0, z, self.yaw, self.pitch)
            proj = project_point(rx, ry, rz, self.cam_dist)
            pts_2d.append(proj)

        for i in range(8):
            p1 = pts_2d[i]
            p2 = pts_2d[(i + 1) % 8]
            if p1 and p2:
                pygame.draw.line(self.screen, (95, 165, 220), (p1[0], p1[1]), (p2[0], p2[1]), 2)

        # Draw 3D Trigram bars for each Bagua sector
        for sec in self.sectors:
            ang = sec.base_angle + self.time * 0.08
            base_r = 122.0
            tx = math.cos(ang)
            tz = math.sin(ang)
            # Tangent vector perpendicular to radial direction
            px_dir = -tz
            pz_dir = tx

            is_sel = (sec.index == self.selected_idx)
            bar_color = JADE_GREEN if is_sel else (210, 185, 120)

            for line_idx, is_solid in enumerate(sec.trigram_lines):
                r_offset = base_r - 14.0 + line_idx * 9.0
                cx = tx * r_offset
                cz = tz * r_offset
                half_w = 13.0

                if is_solid:
                    a = (cx - px_dir * half_w, 2.0, cz - pz_dir * half_w)
                    b = (cx + px_dir * half_w, 2.0, cz + pz_dir * half_w)
                    ra = rotate_point(*a, self.yaw, self.pitch)
                    rb = rotate_point(*b, self.yaw, self.pitch)
                    pa = project_point(*ra, self.cam_dist)
                    pb = project_point(*rb, self.cam_dist)
                    if pa and pb:
                        pygame.draw.line(self.screen, bar_color, (pa[0], pa[1]), (pb[0], pb[1]), 3)
                else:
                    gap = 3.2
                    segs = [
                        ((cx - px_dir * half_w, 2.0, cz - pz_dir * half_w),
                         (cx - px_dir * gap, 2.0, cz - pz_dir * gap)),
                        ((cx + px_dir * gap, 2.0, cz + pz_dir * gap),
                         (cx + px_dir * half_w, 2.0, cz + pz_dir * half_w)),
                    ]
                    for s_a, s_b in segs:
                        ra = rotate_point(*s_a, self.yaw, self.pitch)
                        rb = rotate_point(*s_b, self.yaw, self.pitch)
                        pa = project_point(*ra, self.cam_dist)
                        pb = project_point(*rb, self.cam_dist)
                        if pa and pb:
                            pygame.draw.line(self.screen, bar_color, (pa[0], pa[1]), (pb[0], pb[1]), 3)

    def draw_central_yin_yang(self):
        rx, ry, rz = rotate_point(0.0, 0.0, 0.0, self.yaw, self.pitch)
        proj = project_point(rx, ry, rz, self.cam_dist)
        if not proj:
            return
        cx, cy, scale, _ = proj
        rad = max(24, int(56 * scale))

        # Outer glowing aura rings
        for ring_i in range(3):
            r_glow = rad + 8 + ring_i * 7
            col = YANG_GOLD if ring_i % 2 == 0 else YIN_CYAN
            pygame.draw.circle(self.screen, col, (int(cx), int(cy)), r_glow, 1)

        # Render rotating Yin-Yang onto a transparent surface
        surf_size = rad * 2 + 4
        yy_surf = pygame.Surface((surf_size, surf_size), pygame.SRCALPHA)
        center = (surf_size // 2, surf_size // 2)
        spin = self.time * 1.15

        # Draw full Yin base circle and Yang half polygon
        pygame.draw.circle(yy_surf, YIN_DEEP, center, rad)
        poly_pts = []
        steps = 48
        for i in range(steps + 1):
            a = spin - math.pi / 2 + (math.pi * i / steps)
            poly_pts.append((center[0] + rad * math.cos(a), center[1] + rad * math.sin(a)))
        # S-curve return
        for i in range(steps // 2 + 1):
            a = spin + math.pi / 2 + (math.pi * i / (steps // 2))
            scx = center[0] - (rad * 0.5) * math.cos(spin)
            scy = center[1] - (rad * 0.5) * math.sin(spin)
            poly_pts.append((scx + (rad * 0.5) * math.cos(a), scy + (rad * 0.5) * math.sin(a)))
        for i in range(steps // 2 + 1):
            a = spin + math.pi / 2 - (math.pi * i / (steps // 2))
            scx = center[0] + (rad * 0.5) * math.cos(spin)
            scy = center[1] + (rad * 0.5) * math.sin(spin)
            poly_pts.append((scx + (rad * 0.5) * math.cos(a), scy + (rad * 0.5) * math.sin(a)))

        if len(poly_pts) >= 3:
            pygame.draw.polygon(yy_surf, YANG_GOLD, poly_pts)

        # Lobes & Seed Dots
        yang_lobe = (
            int(center[0] + (rad * 0.5) * math.cos(spin)),
            int(center[1] + (rad * 0.5) * math.sin(spin)),
        )
        yin_lobe = (
            int(center[0] - (rad * 0.5) * math.cos(spin)),
            int(center[1] - (rad * 0.5) * math.sin(spin)),
        )
        pygame.draw.circle(yy_surf, YANG_GOLD, yang_lobe, max(2, rad // 2))
        pygame.draw.circle(yy_surf, YIN_DEEP, yin_lobe, max(2, rad // 2))
        pygame.draw.circle(yy_surf, YIN_CYAN, yang_lobe, max(2, rad // 6))
        pygame.draw.circle(yy_surf, YANG_CORE, yin_lobe, max(2, rad // 6))
        pygame.draw.circle(yy_surf, (255, 255, 255), center, rad, 2)

        self.screen.blit(yy_surf, (int(cx - surf_size // 2), int(cy - surf_size // 2)))

    def get_sector_3d_pos(self, sec):
        ang = sec.base_angle + self.time * 0.16
        wx = sec.orbit_radius * math.cos(ang)
        wz = sec.orbit_radius * math.sin(ang)
        wy = 28.0 * math.sin(self.time * 1.2 + sec.vertical_phase)
        return wx, wy, wz

    def draw_universes_and_qi(self):
        # Compute 3D positions and sort back-to-front (painter's algorithm)
        render_list = []
        sector_world = {}
        for sec in self.sectors:
            wx, wy, wz = self.get_sector_3d_pos(sec)
            sector_world[sec.index] = (wx, wy, wz)
            rx, ry, rz = rotate_point(wx, wy, wz, self.yaw, self.pitch)
            proj = project_point(rx, ry, rz, self.cam_dist)
            if proj:
                render_list.append((proj[3], sec, proj))

        # Draw Qi Energy Streams from Center to each Universe
        for sec in self.sectors:
            wx, wy, wz = sector_world[sec.index]
            pts = []
            for step in range(13):
                t = step / 12.0
                arc_h = math.sin(t * math.pi) * (35.0 if sec.index % 2 == 0 else -35.0)
                px = wx * t
                py = wy * t + arc_h
                pz = wz * t
                rx, ry, rz = rotate_point(px, py, pz, self.yaw, self.pitch)
                proj = project_point(rx, ry, rz, self.cam_dist)
                if proj:
                    pts.append((proj[0], proj[1]))
            if len(pts) >= 2:
                stream_col = YANG_GOLD if sec.balance > 0.5 else YIN_CYAN
                if sec.harmony > 0.84:
                    stream_col = JADE_GREEN
                pygame.draw.lines(self.screen, stream_col, False, pts, 1)

        # Draw flowing Qi particles along arcs
        for p in self.qi_particles:
            sec = self.sectors[p["sector"]]
            wx, wy, wz = sector_world[sec.index]
            t = p["t"] if p["is_yang"] else (1.0 - p["t"])
            arc_h = math.sin(t * math.pi) * (35.0 if sec.index % 2 == 0 else -35.0)
            rx, ry, rz = rotate_point(wx * t, wy * t + arc_h, wz * t, self.yaw, self.pitch)
            proj = project_point(rx, ry, rz, self.cam_dist)
            if proj:
                col = YANG_CORE if p["is_yang"] else YIN_CYAN
                pygame.draw.circle(self.screen, col, (int(proj[0]), int(proj[1])), max(1, int(3 * proj[2])))

        # Draw Universe Orbs sorted from farthest to closest
        render_list.sort(key=lambda item: item[0], reverse=True)
        for _, sec, (sx, sy, scale, _) in render_list:
            rad = max(12, int(24 * scale + sec.pulse_timer * 10))
            sec.screen_pos = (sx, sy)
            sec.screen_radius = rad

            # Blend color between Yin Cyan and Yang Gold
            b = sec.balance
            col = (
                int(YIN_CYAN[0] * (1 - b) + YANG_GOLD[0] * b),
                int(YIN_CYAN[1] * (1 - b) + YANG_GOLD[1] * b),
                int(YIN_CYAN[2] * (1 - b) + YANG_GOLD[2] * b),
            )
            pygame.draw.circle(self.screen, col, (int(sx), int(sy)), rad)
            pygame.draw.circle(self.screen, (255, 255, 255), (int(sx - rad * 0.28), int(sy - rad * 0.28)), max(2, rad // 4))

            # Orbital ring around universe
            ring_rect = pygame.Rect(int(sx - rad * 1.45), int(sy - rad * 0.45), int(rad * 2.9), int(rad * 0.9))
            pygame.draw.ellipse(self.screen, col, ring_rect, 1)

            if sec.index == self.selected_idx:
                pygame.draw.circle(self.screen, JADE_GREEN, (int(sx), int(sy)), rad + 7, 2)

            lbl = self.font_small.render(f"[{sec.index + 1}] {sec.name}", True, TEXT_LIGHT)
            self.screen.blit(lbl, (int(sx - lbl.get_width() // 2), int(sy + rad + 6)))

    def draw_hud(self):
        # Top-Left Mission Panel
        panel_tl = pygame.Surface((430, 128), pygame.SRCALPHA)
        panel_tl.fill(PANEL_BG)
        pygame.draw.rect(panel_tl, PANEL_BORDER, panel_tl.get_rect(), 1, border_radius=8)
        self.screen.blit(panel_tl, (18, 16))

        t1 = self.font_title.render("TAO: MULTIVERSE SIMULATOR 3D", True, YANG_GOLD)
        t2 = self.font_sub.render(f"MAIN QUEST: THE WAY OF HARMONY  |  TIER {self.tier}", True, JADE_GREEN)
        t3 = self.font_body.render(f"Total Qi Resonance: {self.overall_harmony * 100:.1f}% (Target: 85%+)", True, TEXT_LIGHT)
        t4 = self.font_small.render(self.status_banner, True, YIN_CYAN)
        self.screen.blit(t1, (32, 24))
        self.screen.blit(t2, (32, 56))
        self.screen.blit(t3, (32, 82))
        self.screen.blit(t4, (32, 108))

        # Top-Right Selected Sector Inspector
        sec = self.sectors[self.selected_idx]
        panel_tr = pygame.Surface((360, 148), pygame.SRCALPHA)
        panel_tr.fill(PANEL_BG)
        pygame.draw.rect(panel_tr, PANEL_BORDER, panel_tr.get_rect(), 1, border_radius=8)
        self.screen.blit(panel_tr, (WIDTH - 378, 16))

        s1 = self.font_sub.render(f"SECTOR [{sec.index + 1}]: {sec.name.upper()} ({sec.subtitle})", True, YANG_GOLD)
        s2 = self.font_body.render(f"Element: {sec.element}  |  Status: {sec.state_label}", True, TEXT_LIGHT)
        s3 = self.font_body.render(f"Yin {(1 - sec.balance) * 100:.0f}%  <--->  Yang {sec.balance * 100:.0f}%", True, YIN_CYAN)
        self.screen.blit(s1, (WIDTH - 362, 26))
        self.screen.blit(s2, (WIDTH - 362, 54))
        self.screen.blit(s3, (WIDTH - 362, 78))

        # Balance Bar
        bar_x, bar_y, bar_w, bar_h = WIDTH - 362, 108, 326, 16
        pygame.draw.rect(self.screen, YIN_DEEP, (bar_x, bar_y, bar_w, bar_h), border_radius=6)
        yang_w = int(bar_w * sec.balance)
        pygame.draw.rect(self.screen, YANG_GOLD, (bar_x + bar_w - yang_w, bar_y, yang_w, bar_h), border_radius=6)
        # Center 50% Harmony Marker
        pygame.draw.line(self.screen, JADE_GREEN, (bar_x + bar_w // 2, bar_y - 4), (bar_x + bar_w // 2, bar_y + bar_h + 4), 2)

        # Bottom Controls Bar
        panel_bot = pygame.Surface((WIDTH - 36, 46), pygame.SRCALPHA)
        panel_bot.fill(PANEL_BG)
        pygame.draw.rect(panel_bot, PANEL_BORDER, panel_bot.get_rect(), 1, border_radius=8)
        self.screen.blit(panel_bot, (18, HEIGHT - 60))

        ctrl_txt = (
            "[Mouse Drag / WASD] Orbit 3D   |   [Scroll] Zoom   |   [1-8 / Click] Select Sector   |   "
            "[Z] Yin Pulse   |   [X] Yang Pulse   |   [SPACE] Harmonize   |   [B] Cosmic Burst"
        )
        c_surf = self.font_small.render(ctrl_txt, True, TEXT_LIGHT)
        self.screen.blit(c_surf, (WIDTH // 2 - c_surf.get_width() // 2, HEIGHT - 45))

        if self.burst_flash > 0:
            flash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            flash.fill((255, 235, 170, int(140 * self.burst_flash)))
            self.screen.blit(flash, (0, 0))

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            running = self.handle_events()
            self.update(dt)

            self.screen.fill(BG_DEEP)
            self.draw_starfield()
            self.draw_bagua_ring_and_trigrams()
            self.draw_central_yin_yang()
            self.draw_universes_and_qi()
            self.draw_hud()

            pygame.display.flip()

        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    TaoMultiverseSimulator().run()
'''

# Verify Python syntax cleanly
ast.parse(game_code)

build_bat = """@echo off
title Tao Multiverse 3D - Windows EXE Builder
echo ========================================================
echo   TAO: MULTIVERSE SIMULATOR 3D - WINDOWS EXE COMPILER
echo ========================================================
echo.
echo [1/3] Installing Pygame and PyInstaller...
python -m pip install --upgrade pip pygame pyinstaller
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Python was not found in PATH. Please install Python 3.10+ from python.org
    pause
    exit /b 1
)

echo.
echo [2/3] Compiling standalone TaoMultiverse3D.exe...
python -m PyInstaller --noconfirm --onefile --windowed --name "TaoMultiverse3D" tao_multiverse_3d.py

echo.
echo [3/3] Done! Your executable is located at:
echo       dist\\TaoMultiverse3D.exe
echo.
pause
"""

play_bat = """@echo off
title Tao Multiverse 3D - Quick Launch
python -m pip install pygame
python tao_multiverse_3d.py
pause
"""

readme_md = """# TAO: Multiverse Simulator 3D (Windows Edition)

## How to Build the Standalone `.exe` File (1-Click)
1. Extract this ZIP folder anywhere on your Windows PC.
2. Double-click **`build_exe.bat`**.
3. Wait ~20 seconds while PyInstaller packages the game.
4. Run **`dist\\TaoMultiverse3D.exe`** — no Python installation is needed once built!

## Controls
- **Left-Click + Drag** or **W / A / S / D**: Orbit 3D camera around the Taoist Multiverse
- **Mouse Wheel** or **Q / E**: Zoom in and out
- **Click any Universe** or press **1 – 8**: Select one of the 8 Bagua (Pakua) sectors
- **Z**: Channel **Yin Pulse** (cools Yang surges)
- **X**: Channel **Yang Pulse** (warms Yin surges)
- **SPACE** or **C**: Apply **Wu Xing Equilibrium**
- **B**: Trigger **Cosmic Resonance Burst** once Total Qi Resonance reaches 85%+
- **R**: Reset camera view
"""

zip_filename = "TaoMultiverse3D_Windows_Builder.zip"
with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zf:
    zf.writestr("tao_multiverse_3d.py", game_code)
    zf.writestr("build_exe.bat", build_bat)
    zf.writestr("play_now.bat", play_bat)
    zf.writestr("README.md", readme_md)

print("Successfully built:", zip_filename, "Size:", os.path.getsize(zip_filename), "bytes")
