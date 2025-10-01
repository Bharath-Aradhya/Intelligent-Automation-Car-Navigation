
import pygame
import sys
import random
import math
import sqlite3
import matplotlib.pyplot as plt
from datetime import datetime
import time

# ---------------- Pygame Setup ----------------
pygame.init()
WIDTH, HEIGHT = 800, 600
FPS = 30
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Intelligent Car Simulation with DB Logging")

# Colors
ROAD_COLOR = (50, 50, 50)
GRASS_COLOR = (34, 139, 34)
CAR_COLOR = (0, 0, 255)
OBSTACLE_COLOR = (200, 0, 0)
LANE_COLOR = (255, 255, 0)
TEXT_COLOR = (255, 255, 255)
GUIDANCE_COLOR = (0, 255, 0)
WARNING_COLOR = (255, 100, 100)
RADAR_COLOR = (0, 100, 100)
DASHBOARD_COLOR = (30, 30, 60)

# Road boundaries
ROAD_LEFT = 100
ROAD_RIGHT = WIDTH - 100

font = pygame.font.SysFont(None, 24)
clock = pygame.time.Clock()

# ---------------- Classes ----------------
class Car:
    def __init__(self, x, y, width=40, height=60, speed=5):
        self.rect = pygame.Rect(x, y, width, height)
        self.base_speed = speed
        self.current_speed = 0.0  # px/sec

    def move(self, keys, road_left, road_right, height, dt):
        dx, dy = 0.0, 0.0
        if keys[pygame.K_LEFT] and self.rect.left > road_left:
            dx -= self.base_speed
        if keys[pygame.K_RIGHT] and self.rect.right < road_right:
            dx += self.base_speed
        if keys[pygame.K_UP] and self.rect.top > 0:
            dy -= self.base_speed
        if keys[pygame.K_DOWN] and self.rect.bottom < height:
            dy += self.base_speed
        distance = math.hypot(dx, dy)
        self.current_speed = (distance / dt) if dt > 0 else 0.0
        return pygame.Rect(int(self.rect.x + dx), int(self.rect.y + dy), self.rect.width, self.rect.height)

    def draw(self, surface):
        pygame.draw.rect(surface, CAR_COLOR, self.rect)

class Obstacle:
    def __init__(self, x, y, w, h, dynamic=False):
        self.rect = pygame.Rect(x, y, w, h)
        self.dynamic = dynamic
        self.velocity = [2, 0] if dynamic else [0, 0]

    def update(self):
        if self.dynamic:
            self.rect.x += self.velocity[0]
            if self.rect.left <= ROAD_LEFT or self.rect.right >= ROAD_RIGHT:
                self.velocity[0] *= -1

    def draw(self, surface):
        pygame.draw.rect(surface, OBSTACLE_COLOR, self.rect)

# ---------------- Simulation Class ----------------
class Simulation:
    def __init__(self, width=WIDTH, height=HEIGHT, speed=5, radar_range=150, obstacle_count=3):
        self.WIDTH = width
        self.HEIGHT = height
        self.road_left = ROAD_LEFT
        self.road_right = ROAD_RIGHT
        self.car = Car(self.WIDTH//2-20, self.HEIGHT-80, speed=speed)
        # Create obstacles: 2 static + 1 dynamic
        self.obstacles = [
            Obstacle(random.randint(200, WIDTH-200), random.randint(80, HEIGHT-200), 50,50)
            for _ in range(obstacle_count-1)
        ]
        self.obstacles.append(Obstacle(400,100,50,50,dynamic=True))
        self.radar_range = radar_range
        self.warning_message = ""
        self.guidance_message = ""
        # SQLite setup
        self.conn = sqlite3.connect("telemetry.db")
        self.cursor = self.conn.cursor()
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS telemetry(
                timestamp TEXT,
                x INTEGER,
                y INTEGER,
                speed REAL,
                warning TEXT,
                guidance TEXT
            )
        """)
        self.conn.commit()

    def is_collision(self, rect):
        return any(rect.colliderect(o.rect) for o in self.obstacles)

    def check_proximity(self):
        for o in self.obstacles:
            dist = math.hypot(self.car.rect.centerx - o.rect.centerx,
                              self.car.rect.centery - o.rect.centery)
            if dist < 80:
                return True
        return False

    def get_best_route(self):
        car_rect = self.car.rect
        sensor_range = self.radar_range
        left_zone = pygame.Rect(car_rect.left - sensor_range, car_rect.top - 50, sensor_range, car_rect.height + 100)
        right_zone = pygame.Rect(car_rect.right, car_rect.top - 50, sensor_range, car_rect.height + 100)
        forward_zone = pygame.Rect(car_rect.left-20, car_rect.top - sensor_range, car_rect.width+40, sensor_range)
        def nearest_distance(zone):
            distances = []
            for obs in self.obstacles:
                if zone.colliderect(obs.rect):
                    distances.append(math.hypot(car_rect.centerx-obs.rect.centerx,
                                                car_rect.centery-obs.rect.centery))
            return min(distances) if distances else sensor_range
        zones = {"left": nearest_distance(left_zone),
                 "right": nearest_distance(right_zone),
                 "forward": nearest_distance(forward_zone)}
        best = max(zones, key=zones.get)
        if zones[best] >= sensor_range:
            return f"✅ {best.capitalize()} is clear — proceed"
        if best=="left": return "⬅️ Turn left — clearer path"
        if best=="right": return "➡️ Turn right — clearer path"
        return "⬆️ Move forward — clearer path"

    def draw_radar(self, surface):
        cx,cy = self.car.rect.center
        pygame.draw.circle(surface, RADAR_COLOR, (cx,cy), int(self.radar_range),1)
        for obs in self.obstacles:
            if math.hypot(cx-obs.rect.centerx, cy-obs.rect.centery)<=self.radar_range:
                pygame.draw.circle(surface, OBSTACLE_COLOR, obs.rect.center,5)

    def draw_dashboard(self, surface):
        dash_h = 100
        rect = pygame.Rect(0, self.HEIGHT-dash_h,self.WIDTH,dash_h)
        pygame.draw.rect(surface,DASHBOARD_COLOR,rect)
        speed_text = font.render(f"Speed: {self.car.current_speed:.1f} px/s",True,TEXT_COLOR)
        surface.blit(speed_text,(20,self.HEIGHT-dash_h+12))
        if self.warning_message:
            warning_text = font.render(self.warning_message,True,WARNING_COLOR)
            surface.blit(warning_text,(200,self.HEIGHT-dash_h+12))
        if self.guidance_message:
            guidance_text = font.render(self.guidance_message,True,GUIDANCE_COLOR)
            surface.blit(guidance_text,(20,self.HEIGHT-dash_h+60))

    def tick(self, dt):
        for o in self.obstacles:
            o.update()

    def update_messages_for_proposed(self, proposed_rect):
        self.warning_message = ""
        self.guidance_message = ""
        if self.is_collision(proposed_rect):
            self.warning_message = "🚧 Movement blocked!"
            self.guidance_message = self.get_best_route()
        else:
            if self.check_proximity(): self.warning_message="⚠️ Obstacle nearby!"
            self.guidance_message = self.get_best_route()

    def log_to_db(self):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
        self.cursor.execute("INSERT INTO telemetry VALUES (?,?,?,?,?,?)",
                            (ts,self.car.rect.x,self.car.rect.y,self.car.current_speed,
                             self.warning_message,self.guidance_message))
        self.conn.commit()

    def close_db(self):
        self.conn.close()

# ---------------- Main Loop ----------------
def main():
    sim = Simulation()
    running = True
    while running:
        dt = clock.tick(FPS)/1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
        screen.fill(GRASS_COLOR)
        pygame.draw.rect(screen,ROAD_COLOR,(sim.road_left,0,sim.road_right-sim.road_left,sim.HEIGHT))
        for y in range(0,sim.HEIGHT,40):
            pygame.draw.rect(screen,LANE_COLOR,(sim.WIDTH//2-5,y,10,20))

        keys = pygame.key.get_pressed()
        proposed = sim.car.move(keys,sim.road_left,sim.road_right,sim.HEIGHT,dt)
        sim.update_messages_for_proposed(proposed)
        if sim.warning_message != "🚧 Movement blocked!":
            sim.car.rect = proposed
        sim.tick(dt)
        for o in sim.obstacles: o.draw(screen)
        sim.car.draw(screen)
        sim.draw_radar(screen)
        sim.draw_dashboard(screen)
        sim.log_to_db()
        pygame.display.flip()
    sim.close_db()
    pygame.quit()
    print("Simulation ended. Generating graphs...")
    generate_graphs("telemetry.db")
    print("Graphs generated as PNG files.")

# ---------------- Graphing ----------------
def generate_graphs(db_file):
    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()
    cursor.execute("SELECT timestamp, speed, warning, guidance, x, y FROM telemetry")
    data = cursor.fetchall()
    conn.close()
    if not data: return
    timestamps = [datetime.strptime(row[0],"%Y-%m-%d %H:%M:%S.%f") for row in data]
    speeds = [row[1] for row in data]
    warnings = [row[2] for row in data]
    guidance = [row[3] for row in data]
    x_pos = [row[4] for row in data]
    y_pos = [row[5] for row in data]

    # Speed vs Time
    plt.figure(figsize=(8,4))
    plt.plot(timestamps,speeds,label="Speed (px/s)")
    plt.xlabel("Time")
    plt.ylabel("Speed (px/s)")
    plt.title("Car Speed over Time")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig("speed_vs_time.png")
    plt.close()

    # Warning frequency
    warning_flags = [1 if w else 0 for w in warnings]
    plt.figure(figsize=(6,4))
    plt.plot(timestamps,warning_flags,label="Warning Active")
    plt.xlabel("Time")
    plt.ylabel("Warning (1=Active,0=None)")
    plt.title("Warnings over Time")
    plt.grid(True)
    plt.tight_layout()
    plt.savefig("warnings_vs_time.png")
    plt.close()

    # Guidance frequency
    guidance_counts = {"Left":0,"Right":0,"Forward":0,"Clear":0}
    for g in guidance:
        if "left" in g.lower(): guidance_counts["Left"]+=1
        elif "right" in g.lower(): guidance_counts["Right"]+=1
        elif "forward" in g.lower(): guidance_counts["Forward"]+=1
        elif "clear" in g.lower(): guidance_counts["Clear"]+=1
    plt.figure(figsize=(6,4))
    plt.bar(guidance_counts.keys(),guidance_counts.values(),color="green")
    plt.xlabel("Guidance")
    plt.ylabel("Count")
    plt.title("Guidance Decisions Frequency")
    plt.tight_layout()
    plt.savefig("guidance_frequency.png")
    plt.close()

    # Car position heatmap
    plt.figure(figsize=(6,6))
    plt.hexbin(x_pos,y_pos,gridsize=25,cmap="Reds")
    plt.xlabel("X Position")
    plt.ylabel("Y Position")
    plt.title("Car Position Heatmap")
    plt.colorbar(label="Visits")
    plt.gca().invert_yaxis()
    plt.tight_layout()
    plt.savefig("car_position_heatmap.png")
    plt.close()

# ---------------- Run ----------------
if __name__=="__main__":
    main()

