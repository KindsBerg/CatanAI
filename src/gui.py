import math
import pygame

from src.game_state import GameState
from src.random_bot import RandomBot


class CatanGUI:
    """
    Visual Catan interface.

    Controls:
    - Left click: buttons, tiles, intersections, roads, resource cards
    - Mouse wheel: zoom in/out
    - Right click + drag: move/pan around the board

    Current behavior:
    - Human performs setup placements.
    - Bot setup moves happen automatically.
    - Human rolls dice during normal turns.
    - Human builds using legal rules/resources from GameState.
    - Human can trade with the bank using 4:1, 3:1, or 2:1 port rules.
    - If 7 is rolled, human selects a tile, then clicks Place Robber.
    - Human clicks Next Move when finished.
    - Bot automatically takes its turn.
    """

    def __init__(self, game_state: GameState):
        pygame.init()

        self.game_state = game_state
        self.board = game_state.board
        self.bot = RandomBot(player_id=1)

        self.width = 1300
        self.height = 900
        self.screen = pygame.display.set_mode((self.width, self.height))
        pygame.display.set_caption("Catan AI")

        self.clock = pygame.time.Clock()
        self.running = True

        self.font = pygame.font.SysFont(None, 30)
        self.medium_font = pygame.font.SysFont(None, 24)
        self.small_font = pygame.font.SysFont(None, 19)

        # Board drawing settings
        self.scale = 68
        self.min_scale = 35
        self.max_scale = 130
        self.offset_x = self.width // 2
        self.offset_y = self.height // 2 + 40

        # Pan state
        self.is_panning = False
        self.last_mouse_pos: tuple[int, int] | None = None

        self.selected_intersection_id: int | None = None
        self.selected_edge_id: int | None = None
        self.selected_robber_tile_id: int | None = None

        # Trade state
        self.trade_mode = False
        self.trade_give_resource: str | None = None
        self.trade_receive_resource: str | None = None
        self.resource_card_rects: dict[str, pygame.Rect] = {}

        self.resource_types = ["brick", "lumber", "wool", "grain", "ore"]

        self.terrain_colors = {
            "brick": (180, 80, 50),
            "lumber": (50, 140, 70),
            "wool": (145, 210, 100),
            "grain": (230, 205, 90),
            "ore": (130, 130, 140),
            "desert": (220, 190, 130),
        }

        self.buttons = {
            "roll_dice": pygame.Rect(20, 105, 130, 40),
            "build_settlement": pygame.Rect(165, 105, 170, 40),
            "build_road": pygame.Rect(350, 105, 130, 40),
            "build_city": pygame.Rect(495, 105, 130, 40),
            "trade": pygame.Rect(640, 105, 110, 40),
            "next_move": pygame.Rect(765, 105, 145, 40),
            "place_robber": pygame.Rect(925, 105, 150, 40),
        }

    # -------------------------
    # Coordinate conversion / zoom / pan
    # -------------------------

    def board_to_screen(self, x: float, y: float) -> tuple[int, int]:
        screen_x = int(self.offset_x + x * self.scale)
        screen_y = int(self.offset_y - y * self.scale)
        return screen_x, screen_y

    def screen_to_board(self, screen_x: int, screen_y: int) -> tuple[float, float]:
        board_x = (screen_x - self.offset_x) / self.scale
        board_y = (self.offset_y - screen_y) / self.scale
        return board_x, board_y

    def zoom_at_mouse(self, mouse_pos: tuple[int, int], zoom_direction: int) -> None:
        """
        Zooms around the mouse pointer.

        zoom_direction:
            positive = zoom in
            negative = zoom out
        """

        mouse_x, mouse_y = mouse_pos

        board_x_before, board_y_before = self.screen_to_board(mouse_x, mouse_y)

        zoom_factor = 1.12 if zoom_direction > 0 else 1 / 1.12
        new_scale = self.scale * zoom_factor
        new_scale = max(self.min_scale, min(self.max_scale, new_scale))

        self.scale = new_scale

        # Keep the same board coordinate under the mouse after zooming.
        self.offset_x = int(mouse_x - board_x_before * self.scale)
        self.offset_y = int(mouse_y + board_y_before * self.scale)

    def pan_by(self, dx: int, dy: int) -> None:
        self.offset_x += dx
        self.offset_y += dy

    def tile_center_to_screen(self, q: int, r: int) -> tuple[int, int]:
        x = math.sqrt(3) * (q + r / 2)
        y = 1.5 * r
        return self.board_to_screen(x, y)

    def get_hex_points(self, q: int, r: int) -> list[tuple[int, int]]:
        center_x, center_y = self.tile_center_to_screen(q, r)
        points = []

        for corner_index in range(6):
            angle_degrees = 30 + 60 * corner_index
            angle_radians = math.radians(angle_degrees)

            point_x = center_x + int(math.cos(angle_radians) * self.scale)
            point_y = center_y - int(math.sin(angle_radians) * self.scale)

            points.append((point_x, point_y))

        return points

    # -------------------------
    # Main drawing
    # -------------------------

    def draw(self) -> None:
        self.screen.fill((35, 120, 170))

        self.draw_tiles()
        self.draw_edges()
        self.draw_intersections()
        self.draw_ports()

        self.draw_top_panel()
        self.draw_buttons()
        self.draw_dice_panel()
        self.draw_trade_panel()
        self.draw_resource_cards()
        self.draw_player_panels()

        pygame.display.flip()

    def draw_tiles(self) -> None:
        for tile in self.board.tiles:
            points = self.get_hex_points(tile.q, tile.r)
            color = self.terrain_colors.get(tile.terrain, (200, 200, 200))

            pygame.draw.polygon(self.screen, color, points)
            pygame.draw.polygon(self.screen, (30, 30, 30), points, 3)

            if tile.id == self.selected_robber_tile_id:
                pygame.draw.polygon(self.screen, (255, 255, 255), points, 7)
                pygame.draw.polygon(self.screen, (255, 230, 0), points, 4)

            center_x, center_y = self.tile_center_to_screen(tile.q, tile.r)

            terrain_text = self.small_font.render(tile.terrain, True, (0, 0, 0))
            terrain_rect = terrain_text.get_rect(center=(center_x, center_y - 12))
            self.screen.blit(terrain_text, terrain_rect)

            if tile.number is not None:
                number_color = (180, 0, 0) if tile.number in (6, 8) else (0, 0, 0)
                number_text = self.font.render(str(tile.number), True, number_color)
                number_rect = number_text.get_rect(center=(center_x, center_y + 16))
                self.screen.blit(number_text, number_rect)
            else:
                desert_text = self.small_font.render("DESERT", True, (0, 0, 0))
                desert_rect = desert_text.get_rect(center=(center_x, center_y + 16))
                self.screen.blit(desert_text, desert_rect)

            if tile.has_robber:
                pygame.draw.circle(self.screen, (20, 20, 20), (center_x, center_y), 18)
                pygame.draw.circle(self.screen, (255, 255, 255), (center_x, center_y), 18, 2)

                robber_label = self.small_font.render("R", True, (255, 255, 255))
                robber_rect = robber_label.get_rect(center=(center_x, center_y))
                self.screen.blit(robber_label, robber_rect)

    def draw_edges(self) -> None:
        for edge in self.board.edges:
            intersection_a = self.board.get_intersection(edge.intersection_a_id)
            intersection_b = self.board.get_intersection(edge.intersection_b_id)

            ax, ay = self.board_to_screen(intersection_a.x, intersection_a.y)
            bx, by = self.board_to_screen(intersection_b.x, intersection_b.y)

            color = (75, 75, 75)
            width = 5

            if edge.owner is not None:
                player = self.game_state.get_player(edge.owner)
                color = player.color
                width = 8

            if edge.id == self.selected_edge_id:
                color = (255, 255, 255)
                width = 10

            pygame.draw.line(self.screen, color, (ax, ay), (bx, by), width)

    def draw_intersections(self) -> None:
        for intersection in self.board.intersections:
            x, y = self.board_to_screen(intersection.x, intersection.y)

            color = (245, 245, 245)
            radius = max(6, int(self.scale * 0.12))

            if intersection.owner is not None:
                player = self.game_state.get_player(intersection.owner)
                color = player.color
                radius = max(12, int(self.scale * 0.20))

            if intersection.building == "city":
                radius = max(16, int(self.scale * 0.27))

            if intersection.id == self.selected_intersection_id:
                radius += 4

            pygame.draw.circle(self.screen, color, (x, y), radius)
            pygame.draw.circle(self.screen, (0, 0, 0), (x, y), radius, 2)

            if intersection.building == "city":
                pygame.draw.circle(self.screen, (255, 255, 255), (x, y), max(5, radius // 3))

            if self.scale >= 55:
                id_text = self.small_font.render(str(intersection.id), True, (0, 0, 0))
                id_rect = id_text.get_rect(center=(x, y))
                self.screen.blit(id_text, id_rect)

    def draw_ports(self) -> None:
        """
        Draws each port once, centered on the coastal edge that owns the port.

        Important:
        A port is stored on both intersections of a coastal edge, because
        either intersection gives port access. But visually, it should appear
        only once.
        """

        if self.scale < 45:
            return

        drawn_port_edges = set()

        for edge in self.board.edges:
            intersection_a = self.board.get_intersection(edge.intersection_a_id)
            intersection_b = self.board.get_intersection(edge.intersection_b_id)

            # A valid port edge has the same port type on both endpoints.
            if intersection_a.port is None:
                continue

            if intersection_a.port != intersection_b.port:
                continue

            edge_key = tuple(sorted([intersection_a.id, intersection_b.id]))

            if edge_key in drawn_port_edges:
                continue

            drawn_port_edges.add(edge_key)

            port_type = intersection_a.port
            label = "3:1" if port_type == "generic" else f"2:1 {port_type}"

            ax, ay = self.board_to_screen(intersection_a.x, intersection_a.y)
            bx, by = self.board_to_screen(intersection_b.x, intersection_b.y)

            mid_x = (ax + bx) // 2
            mid_y = (ay + by) // 2

            # Push the label outward from the board center.
            center_x = self.offset_x
            center_y = self.offset_y

            outward_x = mid_x - center_x
            outward_y = mid_y - center_y

            length = math.hypot(outward_x, outward_y)

            if length != 0:
                outward_x /= length
                outward_y /= length

            label_x = int(mid_x + outward_x * 35)
            label_y = int(mid_y + outward_y * 35)

            text = self.small_font.render(label, True, (0, 0, 0))
            rect = text.get_rect(center=(label_x, label_y))

            bg_rect = rect.inflate(10, 6)

            pygame.draw.rect(self.screen, (245, 245, 245), bg_rect, border_radius=4)
            pygame.draw.rect(self.screen, (0, 0, 0), bg_rect, 1, border_radius=4)
            self.screen.blit(text, rect)

    # -------------------------
    # Panels and buttons
    # -------------------------

    def draw_top_panel(self) -> None:
        panel_rect = pygame.Rect(0, 0, self.width, 95)
        pygame.draw.rect(self.screen, (240, 240, 240), panel_rect)
        pygame.draw.line(self.screen, (0, 0, 0), (0, 95), (self.width, 95), 2)

        title = self.font.render("Catan AI", True, (0, 0, 0))
        self.screen.blit(title, (20, 10))

        current = self.game_state.get_current_player()

        roll_text = self.game_state.last_roll
        if roll_text is None:
            roll_text = "-"

        game_info = (
            f"Phase: {self.game_state.phase} | "
            f"Turn: {current.name} | "
            f"Last roll: {roll_text} | "
            f"Zoom: {int(self.scale)}"
        )

        info_surface = self.medium_font.render(game_info, True, (0, 0, 0))
        self.screen.blit(info_surface, (20, 42))

        status = self.truncate_text(self.game_state.status_text, 110)
        status_surface = self.small_font.render(status, True, (0, 0, 0))
        self.screen.blit(status_surface, (20, 68))

    def draw_buttons(self) -> None:
        labels = {
            "roll_dice": "Roll Dice",
            "build_settlement": "Build Settlement",
            "build_road": "Build Road",
            "build_city": "Build City",
            "trade": "Trade",
            "next_move": "Next Move",
            "place_robber": "Place Robber",
        }

        for action, rect in self.buttons.items():
            color = (220, 220, 220)

            if self.game_state.selected_action == action:
                color = (255, 230, 120)

            if action == "trade" and self.trade_mode:
                color = (255, 230, 120)

            if action == "place_robber" and self.selected_robber_tile_id is not None:
                color = (255, 230, 120)

            if not self.button_is_available(action):
                color = (170, 170, 170)

            pygame.draw.rect(self.screen, color, rect, border_radius=5)
            pygame.draw.rect(self.screen, (0, 0, 0), rect, 2, border_radius=5)

            text = self.small_font.render(labels[action], True, (0, 0, 0))
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)

    def draw_dice_panel(self) -> None:
        panel = pygame.Rect(1090, 105, 185, 80)
        pygame.draw.rect(self.screen, (245, 245, 245), panel, border_radius=8)
        pygame.draw.rect(self.screen, (0, 0, 0), panel, 2, border_radius=8)

        title = self.medium_font.render("Dice", True, (0, 0, 0))
        self.screen.blit(title, (1105, 115))

        dice = getattr(self.game_state, "last_dice", None)

        if dice is None:
            self.draw_die(1155, 130, None)
            self.draw_die(1210, 130, None)
        else:
            self.draw_die(1155, 130, dice[0])
            self.draw_die(1210, 130, dice[1])

        total = "-"
        if self.game_state.last_roll is not None:
            total = str(self.game_state.last_roll)

        total_text = self.small_font.render(f"Total: {total}", True, (0, 0, 0))
        self.screen.blit(total_text, (1105, 157))

    def draw_die(self, x: int, y: int, value: int | None) -> None:
        die_rect = pygame.Rect(x, y, 42, 42)
        pygame.draw.rect(self.screen, (255, 255, 255), die_rect, border_radius=6)
        pygame.draw.rect(self.screen, (0, 0, 0), die_rect, 2, border_radius=6)

        if value is None:
            dash = self.medium_font.render("-", True, (0, 0, 0))
            dash_rect = dash.get_rect(center=die_rect.center)
            self.screen.blit(dash, dash_rect)
            return

        pip_positions = {
            1: [(0.5, 0.5)],
            2: [(0.25, 0.25), (0.75, 0.75)],
            3: [(0.25, 0.25), (0.5, 0.5), (0.75, 0.75)],
            4: [(0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75)],
            5: [(0.25, 0.25), (0.75, 0.25), (0.5, 0.5), (0.25, 0.75), (0.75, 0.75)],
            6: [(0.25, 0.2), (0.75, 0.2), (0.25, 0.5), (0.75, 0.5), (0.25, 0.8), (0.75, 0.8)],
        }

        for px, py in pip_positions[value]:
            pip_x = int(x + px * 42)
            pip_y = int(y + py * 42)
            pygame.draw.circle(self.screen, (0, 0, 0), (pip_x, pip_y), 4)

    def draw_trade_panel(self) -> None:
        panel = pygame.Rect(1090, 195, 185, 100)
        pygame.draw.rect(self.screen, (245, 245, 245), panel, border_radius=8)
        pygame.draw.rect(self.screen, (0, 0, 0), panel, 2, border_radius=8)

        title = self.medium_font.render("Trade", True, (0, 0, 0))
        self.screen.blit(title, (1105, 205))

        if not self.trade_mode:
            line_1 = "Click Trade,"
            line_2 = "then card -> card"
        elif self.trade_give_resource is None:
            line_1 = "Choose card"
            line_2 = "to give."
        else:
            ratio = self.game_state.get_player_trade_ratio(0, self.trade_give_resource)
            line_1 = f"Give {ratio} {self.trade_give_resource}"
            line_2 = "Choose receive."

        text_1 = self.small_font.render(line_1, True, (0, 0, 0))
        text_2 = self.small_font.render(line_2, True, (0, 0, 0))

        self.screen.blit(text_1, (1105, 237))
        self.screen.blit(text_2, (1105, 260))

    def draw_resource_cards(self) -> None:
        """
        Draws clickable human resource cards at the bottom of the screen.
        """

        human = self.game_state.get_player(0)

        card_width = 105
        card_height = 58
        gap = 12
        start_x = 20
        start_y = self.height - 170

        self.resource_card_rects = {}

        title = self.medium_font.render("Your Resource Deck", True, (0, 0, 0))
        self.screen.blit(title, (start_x, start_y - 28))

        for i, resource in enumerate(self.resource_types):
            x = start_x + i * (card_width + gap)
            y = start_y

            rect = pygame.Rect(x, y, card_width, card_height)
            self.resource_card_rects[resource] = rect

            color = self.terrain_colors[resource]

            if self.trade_give_resource == resource:
                border_color = (255, 255, 255)
                border_width = 5
            elif self.trade_receive_resource == resource:
                border_color = (255, 230, 0)
                border_width = 5
            else:
                border_color = (0, 0, 0)
                border_width = 2

            pygame.draw.rect(self.screen, color, rect, border_radius=8)
            pygame.draw.rect(self.screen, border_color, rect, border_width, border_radius=8)

            name_text = self.small_font.render(resource.capitalize(), True, (0, 0, 0))
            count_text = self.font.render(str(human.resources[resource]), True, (0, 0, 0))

            self.screen.blit(name_text, (x + 8, y + 8))
            self.screen.blit(count_text, (x + 8, y + 28))

            if self.game_state.phase == "normal":
                ratio = self.game_state.get_player_trade_ratio(0, resource)
                ratio_text = self.small_font.render(f"{ratio}:1", True, (0, 0, 0))
                self.screen.blit(ratio_text, (x + 65, y + 32))

    def draw_player_panels(self) -> None:
        human = self.game_state.get_player(0)
        bot = self.game_state.get_player(1)

        human_rect = pygame.Rect(20, self.height - 92, 560, 72)
        bot_rect = pygame.Rect(610, self.height - 92, 560, 72)

        self.draw_single_player_panel(human_rect, human)
        self.draw_single_player_panel(bot_rect, bot)

    def draw_single_player_panel(self, rect: pygame.Rect, player) -> None:
        pygame.draw.rect(self.screen, (245, 245, 245), rect, border_radius=8)
        pygame.draw.rect(self.screen, player.color, rect, 4, border_radius=8)

        title = self.medium_font.render(
            f"{player.name} | VP: {player.victory_points}",
            True,
            (0, 0, 0),
        )
        self.screen.blit(title, (rect.x + 10, rect.y + 8))

        resources = (
            f"Brick {player.resources['brick']}   "
            f"Lumber {player.resources['lumber']}   "
            f"Wool {player.resources['wool']}   "
            f"Grain {player.resources['grain']}   "
            f"Ore {player.resources['ore']}"
        )

        resource_surface = self.small_font.render(resources, True, (0, 0, 0))
        self.screen.blit(resource_surface, (rect.x + 10, rect.y + 36))

    # -------------------------
    # Click detection
    # -------------------------

    def find_clicked_tile(self, mouse_pos: tuple[int, int]) -> int | None:
        mouse_x, mouse_y = mouse_pos

        closest_tile_id = None
        closest_distance = float("inf")

        for tile in self.board.tiles:
            center_x, center_y = self.tile_center_to_screen(tile.q, tile.r)
            distance = math.dist((mouse_x, mouse_y), (center_x, center_y))

            if distance < closest_distance:
                closest_distance = distance
                closest_tile_id = tile.id

        if closest_distance <= self.scale:
            return closest_tile_id

        return None

    def find_clicked_intersection(self, mouse_pos: tuple[int, int]) -> int | None:
        mouse_x, mouse_y = mouse_pos
        click_radius = max(14, int(self.scale * 0.24))

        for intersection in self.board.intersections:
            x, y = self.board_to_screen(intersection.x, intersection.y)
            distance = math.dist((mouse_x, mouse_y), (x, y))

            if distance <= click_radius:
                return intersection.id

        return None

    def find_clicked_edge(self, mouse_pos: tuple[int, int]) -> int | None:
        mouse_x, mouse_y = mouse_pos
        click_distance_threshold = max(8, int(self.scale * 0.14))

        for edge in self.board.edges:
            intersection_a = self.board.get_intersection(edge.intersection_a_id)
            intersection_b = self.board.get_intersection(edge.intersection_b_id)

            ax, ay = self.board_to_screen(intersection_a.x, intersection_a.y)
            bx, by = self.board_to_screen(intersection_b.x, intersection_b.y)

            distance = self.distance_point_to_segment(
                mouse_x,
                mouse_y,
                ax,
                ay,
                bx,
                by,
            )

            if distance <= click_distance_threshold:
                return edge.id

        return None

    def distance_point_to_segment(
        self,
        px: float,
        py: float,
        ax: float,
        ay: float,
        bx: float,
        by: float,
    ) -> float:
        ab_x = bx - ax
        ab_y = by - ay

        ap_x = px - ax
        ap_y = py - ay

        ab_length_squared = ab_x * ab_x + ab_y * ab_y

        if ab_length_squared == 0:
            return math.dist((px, py), (ax, ay))

        t = (ap_x * ab_x + ap_y * ab_y) / ab_length_squared
        t = max(0, min(1, t))

        closest_x = ax + t * ab_x
        closest_y = ay + t * ab_y

        return math.dist((px, py), (closest_x, closest_y))

    # -------------------------
    # Gameplay click handling
    # -------------------------

    def handle_mouse_click(self, mouse_pos: tuple[int, int]) -> None:
        if self.handle_resource_card_click(mouse_pos):
            return

        for action, rect in self.buttons.items():
            if rect.collidepoint(mouse_pos):
                self.handle_button_click(action)
                return

        if self.game_state.must_move_robber:
            clicked_tile = self.find_clicked_tile(mouse_pos)

            if clicked_tile is not None:
                old_robber_tile_id = self.game_state.get_robber_tile_id()

                if clicked_tile == old_robber_tile_id:
                    self.game_state.status_text = "Robber must move to a different tile."
                    return

                self.selected_robber_tile_id = clicked_tile
                self.selected_intersection_id = None
                self.selected_edge_id = None

                self.game_state.status_text = (
                    f"Selected tile {clicked_tile} for robber. "
                    f"Click Place Robber to confirm."
                )
                return

            self.game_state.status_text = "Click a tile, then click Place Robber."
            return

        clicked_intersection = self.find_clicked_intersection(mouse_pos)

        if clicked_intersection is not None:
            self.selected_intersection_id = clicked_intersection
            self.selected_edge_id = None
            self.selected_robber_tile_id = None
            self.game_state.handle_intersection_click(clicked_intersection)
            self.auto_run_bot_if_needed()
            return

        clicked_edge = self.find_clicked_edge(mouse_pos)

        if clicked_edge is not None:
            self.selected_edge_id = clicked_edge
            self.selected_intersection_id = None
            self.selected_robber_tile_id = None
            self.game_state.handle_edge_click(clicked_edge)
            self.auto_run_bot_if_needed()
            return

        self.game_state.status_text = "Clicked empty space."

    def handle_button_click(self, action: str) -> None:
        if action == "roll_dice":
            self.cancel_trade_mode()
            self.selected_robber_tile_id = None
            self.game_state.roll_dice()

        elif action == "next_move":
            self.cancel_trade_mode()
            self.selected_robber_tile_id = None
            self.handle_next_move()

        elif action == "place_robber":
            self.confirm_place_robber()

        elif action == "trade":
            if not self.button_is_available("trade"):
                self.game_state.status_text = "You must be in your normal turn and roll dice before trading."
                return

            self.trade_mode = True
            self.trade_give_resource = None
            self.trade_receive_resource = None
            self.game_state.selected_action = "trade"
            self.game_state.status_text = "Trade mode: click resource to give, then resource to receive."

        else:
            self.cancel_trade_mode()
            self.selected_robber_tile_id = None
            self.game_state.set_action(action)

    def confirm_place_robber(self) -> None:
        if not self.game_state.must_move_robber:
            self.game_state.status_text = "Robber does not need to be moved right now."
            return

        if self.selected_robber_tile_id is None:
            self.game_state.status_text = "Select a tile first, then click Place Robber."
            return

        success = self.game_state.move_robber(
            player_id=self.game_state.current_player_id,
            tile_id=self.selected_robber_tile_id,
        )

        if success:
            self.selected_robber_tile_id = None

    def handle_resource_card_click(self, mouse_pos: tuple[int, int]) -> bool:
        """
        Handles clicking resource cards during trade mode.
        Returns True if a resource card was clicked.
        """

        if not self.trade_mode:
            return False

        for resource, rect in self.resource_card_rects.items():
            if rect.collidepoint(mouse_pos):
                if self.trade_give_resource is None:
                    self.trade_give_resource = resource
                    ratio = self.game_state.get_player_trade_ratio(0, resource)
                    self.game_state.status_text = (
                        f"Giving {resource}. Need {ratio}:1. "
                        f"Now click resource to receive."
                    )
                    return True

                self.trade_receive_resource = resource

                success = self.game_state.trade_with_bank(
                    player_id=0,
                    give_resource=self.trade_give_resource,
                    receive_resource=self.trade_receive_resource,
                )

                if success:
                    self.cancel_trade_mode()
                else:
                    self.trade_receive_resource = None

                return True

        return False

    def handle_next_move(self) -> None:
        if self.game_state.phase == "initial_setup":
            self.game_state.status_text = "Finish initial setup first."
            return

        if self.game_state.current_player_id != 0:
            self.game_state.status_text = "It is not your turn."
            return

        if self.game_state.must_move_robber:
            self.game_state.status_text = "Place the robber before ending your turn."
            return

        self.game_state.end_turn()
        self.auto_run_bot_if_needed()

    def auto_run_bot_if_needed(self) -> None:
        """
        Runs bot moves automatically whenever the game state says it is the bot's turn.
        """

        safety_counter = 0

        while self.game_state.current_player_id == 1 and safety_counter < 10:
            self.bot.make_move(self.game_state)
            safety_counter += 1

            if self.game_state.phase == "normal" and self.game_state.current_player_id == 0:
                break

            if self.game_state.phase == "initial_setup" and self.game_state.current_player_id == 0:
                break

    def cancel_trade_mode(self) -> None:
        self.trade_mode = False
        self.trade_give_resource = None
        self.trade_receive_resource = None

        if self.game_state.selected_action == "trade":
            self.game_state.selected_action = None

    def button_is_available(self, action: str) -> bool:
        if action == "place_robber":
            return self.game_state.must_move_robber and self.selected_robber_tile_id is not None

        if action == "next_move":
            return (
                self.game_state.phase == "normal"
                and self.game_state.current_player_id == 0
                and not self.game_state.must_move_robber
            )

        if action == "roll_dice":
            return (
                self.game_state.phase == "normal"
                and self.game_state.current_player_id == 0
                and not self.game_state.has_rolled
                and not self.game_state.must_move_robber
            )

        if action in ("build_settlement", "build_road", "build_city", "trade"):
            return (
                self.game_state.phase == "normal"
                and self.game_state.current_player_id == 0
                and self.game_state.has_rolled
                and not self.game_state.must_move_robber
            )

        return True

    def truncate_text(self, text: str, max_chars: int) -> str:
        if len(text) <= max_chars:
            return text

        return text[: max_chars - 3] + "..."

    # -------------------------
    # Main loop
    # -------------------------

    def run(self) -> None:
        self.auto_run_bot_if_needed()

        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False

                elif event.type == pygame.MOUSEWHEEL:
                    mouse_pos = pygame.mouse.get_pos()
                    self.zoom_at_mouse(mouse_pos, event.y)

                elif event.type == pygame.MOUSEBUTTONDOWN:
                    if event.button == 1:
                        self.handle_mouse_click(event.pos)

                    elif event.button == 3:
                        self.is_panning = True
                        self.last_mouse_pos = event.pos

                elif event.type == pygame.MOUSEBUTTONUP:
                    if event.button == 3:
                        self.is_panning = False
                        self.last_mouse_pos = None

                elif event.type == pygame.MOUSEMOTION:
                    if self.is_panning and self.last_mouse_pos is not None:
                        current_x, current_y = event.pos
                        last_x, last_y = self.last_mouse_pos

                        dx = current_x - last_x
                        dy = current_y - last_y

                        self.pan_by(dx, dy)
                        self.last_mouse_pos = event.pos

            self.draw()
            self.clock.tick(60)

        pygame.quit()