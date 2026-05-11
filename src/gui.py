import math
import pygame

from src.game_state import GameState
from src.random_bot import RandomBot
from src.rules import (
    RESOURCE_TYPES,
    can_place_initial_settlement,
    can_place_initial_road,
    can_build_settlement,
    can_build_road,
    can_build_free_road,
    can_build_city,
)


class CatanGUI:
    """
    Visual Catan interface.

    Main interaction style:
    - Click a corner/intersection to open a settlement/city confirmation popup.
    - Click an edge/road spot to open a road confirmation popup.
    - If an action is illegal, the popup still appears but shows an X/disabled state.
    - Roll, trade, buy dev card, next turn, robber, and discard are handled from the bottom bar.
    - Human can choose exact cards to discard after a 7.
    - Human resource deck only shows cards with count > 0.
    - Development cards are clickable and playable from the bottom dev-card row.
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
        self.tiny_font = pygame.font.SysFont(None, 16)
        self.large_font = pygame.font.SysFont(None, 38)

        self.right_panel_x = 970
        self.right_panel_width = 310

        self.bottom_panel_y = 710
        self.bottom_panel_height = 170

        self.board_view_rect = pygame.Rect(0, 0, self.right_panel_x, self.bottom_panel_y)
        self.bottom_hud_rect = pygame.Rect(
            16,
            self.bottom_panel_y + 10,
            self.right_panel_x - 32,
            self.bottom_panel_height,
        )

        self.log_rect = pygame.Rect(self.right_panel_x + 12, 14, self.right_panel_width - 24, 315)
        self.card_bar_rect = pygame.Rect(self.right_panel_x + 12, 345, self.right_panel_width - 24, 96)
        self.player_panel_area = pygame.Rect(self.right_panel_x + 12, 465, self.right_panel_width - 24, 415)

        self.scale = 62
        self.min_scale = 35
        self.max_scale = 130
        self.offset_x = self.board_view_rect.centerx
        self.offset_y = self.board_view_rect.centery + 25

        self.is_panning = False
        self.last_mouse_pos: tuple[int, int] | None = None

        self.selected_intersection_id: int | None = None
        self.selected_edge_id: int | None = None
        self.selected_robber_tile_id: int | None = None

        self.context_popup_rects: dict[str, pygame.Rect] = {}
        self.context_popup_anchor: tuple[int, int] | None = None
        self.context_popup_kind: str | None = None

        self.resource_types = list(RESOURCE_TYPES)

        self.trade_mode = False
        self.trade_give_resource: str | None = None
        self.trade_receive_resource: str | None = None
        self.trade_selected_count = 0
        self.resource_card_rects: dict[str, pygame.Rect] = {}
        self.receive_card_rects: dict[str, pygame.Rect] = {}

        self.discard_selection = {resource: 0 for resource in self.resource_types}

        # Clickable development-card UI.
        self.dev_card_rects: dict[str, pygame.Rect] = {}
        self.resource_choice_rects: dict[str, pygame.Rect] = {}

        self.terrain_colors = {
            "brick": (180, 80, 50),
            "lumber": (50, 140, 70),
            "wool": (145, 210, 100),
            "grain": (230, 205, 90),
            "ore": (130, 130, 140),
            "desert": (220, 190, 130),
        }

        self.resource_labels = {
            "brick": "Brick",
            "lumber": "Wood",
            "wool": "Sheep",
            "grain": "Wheat",
            "ore": "Ore",
        }

        self.dev_card_labels = {
            "knight": "Knight",
            "victory_point": "VP",
            "road_building": "Roads",
            "year_of_plenty": "Plenty",
            "monopoly": "Mono",
        }

        self.dev_card_full_names = {
            "knight": "Knight",
            "victory_point": "Victory Point",
            "road_building": "Road Building",
            "year_of_plenty": "Year of Plenty",
            "monopoly": "Monopoly",
        }

        self.buttons: dict[str, pygame.Rect] = {}
        self.gui_log: list[str] = []
        self.last_seen_status_text = ""

        self.update_layout_rects()

    # -------------------------
    # Layout helpers
    # -------------------------

    def update_layout_rects(self) -> None:
        button_w = 80
        button_h = 58
        gap = 8

        y = self.bottom_hud_rect.y + 94
        start_x = self.bottom_hud_rect.x + 300

        self.buttons = {
            "roll_dice": pygame.Rect(start_x, y, button_w, button_h),
            "trade": pygame.Rect(start_x + 1 * (button_w + gap), y, button_w, button_h),
            "buy_development_card": pygame.Rect(start_x + 2 * (button_w + gap), y, button_w + 20, button_h),
            "next_move": pygame.Rect(start_x + 3 * (button_w + gap) + 20, y, button_w, button_h),
            "place_robber": pygame.Rect(start_x + 4 * (button_w + gap) + 20, y, button_w, button_h),
            "confirm_discard": pygame.Rect(start_x + 5 * (button_w + gap) + 20, y, button_w + 20, button_h),
        }

    def board_to_screen(self, x: float, y: float) -> tuple[int, int]:
        screen_x = int(self.offset_x + x * self.scale)
        screen_y = int(self.offset_y - y * self.scale)
        return screen_x, screen_y

    def screen_to_board(self, screen_x: int, screen_y: int) -> tuple[float, float]:
        board_x = (screen_x - self.offset_x) / self.scale
        board_y = (self.offset_y - screen_y) / self.scale
        return board_x, board_y

    def zoom_at_mouse(self, mouse_pos: tuple[int, int], zoom_direction: int) -> None:
        mouse_x, mouse_y = mouse_pos
        board_x_before, board_y_before = self.screen_to_board(mouse_x, mouse_y)

        zoom_factor = 1.12 if zoom_direction > 0 else 1 / 1.12
        new_scale = self.scale * zoom_factor
        new_scale = max(self.min_scale, min(self.max_scale, new_scale))

        self.scale = new_scale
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
        self.update_gui_log()

        self.screen.fill((35, 120, 170))

        self.draw_tiles()
        self.draw_edges()
        self.draw_intersections()
        self.draw_ports()

        self.draw_top_banner()
        self.draw_right_sidebar()
        self.draw_bottom_hud()
        self.draw_context_popup()
        self.draw_development_choice_panel()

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
                id_text = self.tiny_font.render(str(intersection.id), True, (0, 0, 0))
                id_rect = id_text.get_rect(center=(x, y))
                self.screen.blit(id_text, id_rect)

    def draw_ports(self) -> None:
        if self.scale < 45:
            return

        drawn_port_edges = set()

        for edge in self.board.edges:
            intersection_a = self.board.get_intersection(edge.intersection_a_id)
            intersection_b = self.board.get_intersection(edge.intersection_b_id)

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
    # Top / right / bottom UI
    # -------------------------

    def draw_top_banner(self) -> None:
        current = self.game_state.get_current_player()

        banner = pygame.Rect(290, 18, 430, 42)
        pygame.draw.rect(self.screen, (238, 233, 224), banner, border_radius=4)
        pygame.draw.rect(self.screen, (55, 55, 55), banner, 2, border_radius=4)

        roll_text = "-"
        if self.game_state.last_roll is not None:
            roll_text = str(self.game_state.last_roll)

        text = f"Phase: {self.game_state.phase} | Turn: {current.name} | Roll: {roll_text}"
        surface = self.medium_font.render(text, True, (0, 0, 0))
        rect = surface.get_rect(center=banner.center)
        self.screen.blit(surface, rect)

    def draw_right_sidebar(self) -> None:
        self.draw_log_panel()
        self.draw_card_bar_panel()
        self.draw_player_panels()

    def draw_log_panel(self) -> None:
        pygame.draw.rect(self.screen, (238, 233, 224), self.log_rect, border_radius=4)
        pygame.draw.rect(self.screen, (40, 40, 40), self.log_rect, 2, border_radius=4)

        title = self.medium_font.render("Game Log", True, (0, 0, 0))
        self.screen.blit(title, (self.log_rect.x + 14, self.log_rect.y + 12))

        pygame.draw.line(
            self.screen,
            (170, 170, 170),
            (self.log_rect.x + 12, self.log_rect.y + 42),
            (self.log_rect.right - 12, self.log_rect.y + 42),
            1,
        )

        y = self.log_rect.y + 55
        visible_lines = self.gui_log[-11:]

        for line in visible_lines:
            wrapped = self.wrap_text(line, 38)

            for wrapped_line in wrapped[:2]:
                surface = self.small_font.render(wrapped_line, True, (0, 0, 0))
                self.screen.blit(surface, (self.log_rect.x + 14, y))
                y += 20

            y += 4

            if y > self.log_rect.bottom - 22:
                break

    def draw_card_bar_panel(self) -> None:
        pygame.draw.rect(self.screen, (238, 233, 224), self.card_bar_rect, border_radius=4)
        pygame.draw.rect(self.screen, (40, 40, 40), self.card_bar_rect, 2, border_radius=4)

        human = self.game_state.get_player(0)
        self.game_state.ensure_development_fields(human)

        start_x = self.card_bar_rect.x + 14
        y = self.card_bar_rect.y + 17

        dev_total = sum(human.development_cards.values())
        card_total = human.total_resource_count()

        bank_box = pygame.Rect(start_x, y, 42, 52)
        pygame.draw.rect(self.screen, (210, 195, 150), bank_box, border_radius=5)
        pygame.draw.rect(self.screen, (80, 70, 45), bank_box, 2, border_radius=5)
        bank_text = self.tiny_font.render("Bank", True, (0, 0, 0))
        self.screen.blit(bank_text, (bank_box.x + 7, bank_box.y + 18))

        resource_box = pygame.Rect(start_x + 58, y, 70, 52)
        pygame.draw.rect(self.screen, (80, 170, 215), resource_box, border_radius=5)
        pygame.draw.rect(self.screen, (30, 90, 140), resource_box, 2, border_radius=5)
        self.screen.blit(self.small_font.render("Cards", True, (0, 0, 0)), (resource_box.x + 8, resource_box.y + 6))
        self.screen.blit(self.medium_font.render(str(card_total), True, (0, 0, 0)), (resource_box.x + 26, resource_box.y + 27))

        dev_box = pygame.Rect(start_x + 138, y, 70, 52)
        pygame.draw.rect(self.screen, (130, 100, 190), dev_box, border_radius=5)
        pygame.draw.rect(self.screen, (70, 50, 120), dev_box, 2, border_radius=5)
        self.screen.blit(self.small_font.render("Dev", True, (0, 0, 0)), (dev_box.x + 15, dev_box.y + 6))
        self.screen.blit(self.medium_font.render(str(dev_total), True, (0, 0, 0)), (dev_box.x + 28, dev_box.y + 27))

        remaining = len(getattr(self.game_state, "development_deck", []))
        remain_text = self.small_font.render(f"Deck {remaining}", True, (0, 0, 0))
        self.screen.blit(remain_text, (start_x + 218, y + 17))

    def draw_bottom_hud(self) -> None:
        pygame.draw.rect(self.screen, (236, 231, 220), self.bottom_hud_rect, border_radius=8)
        pygame.draw.rect(self.screen, (45, 45, 45), self.bottom_hud_rect, 2, border_radius=8)

        self.draw_status_box()
        self.draw_resource_cards()
        self.draw_dice_panel()
        self.draw_buttons()
        self.draw_dev_cards_bottom()

    def draw_status_box(self) -> None:
        status_rect = pygame.Rect(
            self.bottom_hud_rect.x + 12,
            self.bottom_hud_rect.y + 18,
            260,
            130,
        )

        pygame.draw.rect(self.screen, (248, 246, 240), status_rect, border_radius=6)
        pygame.draw.rect(self.screen, (130, 130, 130), status_rect, 2, border_radius=6)

        current = self.game_state.get_current_player()

        title = self.medium_font.render("Current Status", True, (0, 0, 0))
        self.screen.blit(title, (status_rect.x + 14, status_rect.y + 12))

        lines = [
            f"Turn: {current.name}",
            f"Phase: {self.game_state.phase}",
            f"Selected: {self.get_selected_label()}",
            self.truncate_text(self.game_state.status_text, 28),
        ]

        y = status_rect.y + 42
        for line in lines:
            surface = self.small_font.render(line, True, (0, 0, 0))
            self.screen.blit(surface, (status_rect.x + 14, y))
            y += 23

    def draw_dice_panel(self) -> None:
        dice_panel = pygame.Rect(
            self.bottom_hud_rect.right - 92,
            self.bottom_hud_rect.y + 18,
            78,
            42,
        )

        pygame.draw.rect(self.screen, (248, 246, 240), dice_panel, border_radius=6)
        pygame.draw.rect(self.screen, (130, 130, 130), dice_panel, 2, border_radius=6)

        dice = getattr(self.game_state, "last_dice", None)
        dice_x = dice_panel.x + 7
        dice_y = dice_panel.y + 6

        if dice is None:
            self.draw_die(dice_x, dice_y, None, size=30)
            self.draw_die(dice_x + 36, dice_y, None, size=30)
        else:
            self.draw_die(dice_x, dice_y, dice[0], size=30)
            self.draw_die(dice_x + 36, dice_y, dice[1], size=30)

    def draw_buttons(self) -> None:
        labels = {
            "roll_dice": "Roll",
            "trade": "Trade",
            "buy_development_card": "Buy Dev",
            "next_move": "Next",
            "place_robber": "Robber",
            "confirm_discard": "Discard",
        }

        icons = {
            "roll_dice": "D",
            "trade": "T",
            "buy_development_card": "DEV",
            "next_move": "N",
            "place_robber": "R",
            "confirm_discard": "X",
        }

        for action, rect in self.buttons.items():
            available = self.button_is_available(action)

            color = (190, 225, 235)
            border_color = (50, 120, 140)

            if action == "roll_dice":
                color = (95, 205, 115) if available else (150, 170, 150)
                border_color = (20, 110, 40)

            elif action == "next_move":
                color = (95, 155, 235) if available else (145, 155, 175)
                border_color = (30, 80, 170)

            elif action == "confirm_discard":
                color = (235, 110, 95) if available else (175, 145, 140)
                border_color = (160, 35, 25)

            elif action == "buy_development_card":
                color = (160, 130, 210) if available else (170, 170, 170)
                border_color = (80, 50, 130)

            if action == "trade" and self.trade_mode:
                color = (255, 230, 120)
                border_color = (170, 125, 20)

            if action == "place_robber" and self.selected_robber_tile_id is not None:
                color = (255, 230, 120)
                border_color = (170, 125, 20)

            if not available and action not in ("roll_dice", "next_move", "confirm_discard", "buy_development_card"):
                color = (170, 170, 170)
                border_color = (90, 90, 90)

            pygame.draw.rect(self.screen, color, rect, border_radius=8)
            pygame.draw.rect(self.screen, (255, 255, 255), rect, 2, border_radius=8)
            pygame.draw.rect(self.screen, border_color, rect, 2, border_radius=8)

            icon_text = self.medium_font.render(icons[action], True, (0, 0, 0))
            icon_rect = icon_text.get_rect(center=(rect.centerx, rect.y + 21))
            self.screen.blit(icon_text, icon_rect)

            label_text = self.small_font.render(labels[action], True, (0, 0, 0))
            label_rect = label_text.get_rect(center=(rect.centerx, rect.y + 45))
            self.screen.blit(label_text, label_rect)

    def draw_resource_cards(self) -> None:
        human = self.game_state.get_player(0)

        card_width = 64
        card_height = 52
        gap = 8

        start_x = self.bottom_hud_rect.x + 300
        start_y = self.bottom_hud_rect.y + 18

        self.resource_card_rects = {}

        visible_resources = [
            resource
            for resource in self.resource_types
            if human.resources[resource] > 0
        ]

        if not visible_resources:
            empty_text = self.small_font.render("No resource cards", True, (0, 0, 0))
            self.screen.blit(empty_text, (start_x, start_y + 16))
        else:
            for i, resource in enumerate(visible_resources):
                x = start_x + i * (card_width + gap)
                y = start_y

                rect = pygame.Rect(x, y, card_width, card_height)
                self.resource_card_rects[resource] = rect

                color = self.terrain_colors[resource]

                border_color = (40, 40, 40)
                border_width = 2

                if getattr(self.game_state, "must_discard", False):
                    if self.discard_selection[resource] > 0:
                        border_color = (255, 80, 80)
                        border_width = 5

                elif self.trade_give_resource == resource:
                    border_color = (255, 255, 255)
                    border_width = 5

                pygame.draw.rect(self.screen, color, rect, border_radius=6)
                pygame.draw.rect(self.screen, border_color, rect, border_width, border_radius=6)

                name_text = self.tiny_font.render(self.resource_labels[resource], True, (0, 0, 0))
                count_text = self.medium_font.render(str(human.resources[resource]), True, (0, 0, 0))

                self.screen.blit(name_text, (x + 6, y + 6))
                self.screen.blit(count_text, (x + 8, y + 25))

                if getattr(self.game_state, "must_discard", False):
                    selected = self.discard_selection[resource]
                    selected_text = self.tiny_font.render(f"sel {selected}", True, (0, 0, 0))
                    self.screen.blit(selected_text, (x + 34, y + 31))

                elif self.trade_mode and self.trade_give_resource == resource:
                    ratio = self.game_state.get_player_trade_ratio(0, resource)
                    selected_text = self.tiny_font.render(
                        f"{self.trade_selected_count}/{ratio}",
                        True,
                        (0, 0, 0),
                    )
                    self.screen.blit(selected_text, (x + 34, y + 31))

                elif self.game_state.phase == "normal":
                    ratio = self.game_state.get_player_trade_ratio(0, resource)
                    ratio_text = self.tiny_font.render(f"{ratio}:1", True, (0, 0, 0))
                    self.screen.blit(ratio_text, (x + 38, y + 31))

        self.draw_trade_receive_options()
        self.draw_discard_summary()

    def draw_trade_receive_options(self) -> None:
        self.receive_card_rects = {}

        if not self.trade_mode:
            return

        if self.trade_give_resource is None:
            return

        ratio = self.game_state.get_player_trade_ratio(0, self.trade_give_resource)

        if self.trade_selected_count < ratio:
            return

        card_width = 58
        card_height = 36
        gap = 7

        start_x = self.bottom_hud_rect.x + 300
        start_y = self.bottom_hud_rect.y + 74

        label = self.tiny_font.render("Receive:", True, (0, 0, 0))
        self.screen.blit(label, (start_x, start_y - 15))

        receive_options = [
            resource
            for resource in self.resource_types
            if resource != self.trade_give_resource
        ]

        for i, resource in enumerate(receive_options):
            x = start_x + i * (card_width + gap)
            y = start_y

            rect = pygame.Rect(x, y, card_width, card_height)
            self.receive_card_rects[resource] = rect

            pygame.draw.rect(self.screen, self.terrain_colors[resource], rect, border_radius=5)
            pygame.draw.rect(self.screen, (30, 30, 30), rect, 2, border_radius=5)

            name_text = self.tiny_font.render(self.resource_labels[resource], True, (0, 0, 0))
            self.screen.blit(name_text, (x + 5, y + 11))

    def draw_discard_summary(self) -> None:
        if not getattr(self.game_state, "must_discard", False):
            return

        selected_total = sum(self.discard_selection.values())
        required = self.game_state.discard_required_count
        remaining = max(0, required - selected_total)

        x = self.bottom_hud_rect.x + 300
        y = self.bottom_hud_rect.y + 74

        text = f"Discard selected: {selected_total}/{required} | Remaining: {remaining}"
        surface = self.small_font.render(text, True, (150, 0, 0))
        self.screen.blit(surface, (x, y))

        pile_parts = [
            f"{resource[:3]} x{amount}"
            for resource, amount in self.discard_selection.items()
            if amount > 0
        ]

        if pile_parts:
            pile_text = ", ".join(pile_parts)
        else:
            pile_text = "Click cards to choose discard."

        pile_surface = self.tiny_font.render(pile_text, True, (0, 0, 0))
        self.screen.blit(pile_surface, (x, y + 22))

    def draw_dev_cards_bottom(self) -> None:
        human = self.game_state.get_player(0)
        self.game_state.ensure_development_fields(human)

        self.dev_card_rects = {}

        x = self.bottom_hud_rect.right - 300
        y = self.bottom_hud_rect.y + 70

        dev_cards = [
            (card, amount)
            for card, amount in human.development_cards.items()
            if amount > 0
        ]

        if not dev_cards:
            return

        label = self.tiny_font.render("Development Cards:", True, (0, 0, 0))
        self.screen.blit(label, (x, y - 16))

        card_w = 54
        card_h = 34
        gap = 6

        for i, (card, amount) in enumerate(dev_cards):
            rect = pygame.Rect(x + i * (card_w + gap), y, card_w, card_h)
            self.dev_card_rects[card] = rect

            playable = self.dev_card_is_playable(card)

            if card == "victory_point":
                color = (210, 190, 100)
                border = (110, 90, 30)
            elif playable:
                color = (150, 120, 210)
                border = (70, 45, 130)
            else:
                color = (170, 170, 170)
                border = (90, 90, 90)

            pygame.draw.rect(self.screen, color, rect, border_radius=5)
            pygame.draw.rect(self.screen, border, rect, 2, border_radius=5)

            text = self.tiny_font.render(self.dev_card_labels.get(card, card[:4]), True, (0, 0, 0))
            self.screen.blit(text, (rect.x + 5, rect.y + 5))

            amount_text = self.tiny_font.render(str(amount), True, (0, 0, 0))
            self.screen.blit(amount_text, (rect.right - 12, rect.bottom - 14))

            if not playable and card != "victory_point":
                pygame.draw.line(self.screen, (150, 0, 0), rect.topleft, rect.bottomright, 2)
                pygame.draw.line(self.screen, (150, 0, 0), rect.topright, rect.bottomleft, 2)

    def draw_development_choice_panel(self) -> None:
        """
        Shows resource choice buttons for:
        - Year of Plenty
        - Monopoly
        """

        self.resource_choice_rects = {}

        selected_action = getattr(self.game_state, "selected_action", None)

        if selected_action not in ("year_of_plenty_choice", "monopoly_choice"):
            return

        panel = pygame.Rect(270, 600, 430, 92)
        pygame.draw.rect(self.screen, (238, 233, 224), panel, border_radius=8)
        pygame.draw.rect(self.screen, (45, 45, 45), panel, 2, border_radius=8)

        if selected_action == "year_of_plenty_choice":
            selected_count = len(getattr(self.game_state, "pending_year_of_plenty_choices", []))
            title_text = f"Year of Plenty: choose {2 - selected_count} more resource(s)"
        else:
            title_text = "Monopoly: choose resource to take"

        title = self.small_font.render(title_text, True, (0, 0, 0))
        self.screen.blit(title, (panel.x + 14, panel.y + 10))

        card_w = 70
        card_h = 42
        gap = 8
        start_x = panel.x + 14
        start_y = panel.y + 40

        for i, resource in enumerate(self.resource_types):
            x = start_x + i * (card_w + gap)
            y = start_y

            rect = pygame.Rect(x, y, card_w, card_h)
            self.resource_choice_rects[resource] = rect

            pygame.draw.rect(self.screen, self.terrain_colors[resource], rect, border_radius=6)
            pygame.draw.rect(self.screen, (45, 45, 45), rect, 2, border_radius=6)

            label = self.tiny_font.render(self.resource_labels[resource], True, (0, 0, 0))
            label_rect = label.get_rect(center=rect.center)
            self.screen.blit(label, label_rect)

    def draw_player_panels(self) -> None:
        human = self.game_state.get_player(0)
        bot = self.game_state.get_player(1)

        human_rect = pygame.Rect(self.player_panel_area.x, self.player_panel_area.y, self.player_panel_area.w, 190)
        bot_rect = pygame.Rect(self.player_panel_area.x, self.player_panel_area.y + 210, self.player_panel_area.w, 190)

        self.draw_single_player_panel(human_rect, human)
        self.draw_single_player_panel(bot_rect, bot)

    def draw_single_player_panel(self, rect: pygame.Rect, player) -> None:
        self.game_state.ensure_development_fields(player)

        pygame.draw.rect(self.screen, (238, 233, 224), rect, border_radius=6)
        pygame.draw.rect(self.screen, player.color, rect, 4, border_radius=6)

        name = self.truncate_text(player.name, 20)
        title = self.medium_font.render(name, True, (0, 0, 0))
        self.screen.blit(title, (rect.x + 14, rect.y + 12))

        vp_text = self.large_font.render(str(player.victory_points), True, (0, 0, 0))
        vp_box = pygame.Rect(rect.right - 58, rect.y + 12, 42, 42)
        pygame.draw.rect(self.screen, (248, 246, 240), vp_box, border_radius=5)
        pygame.draw.rect(self.screen, (90, 90, 90), vp_box, 2, border_radius=5)
        vp_rect = vp_text.get_rect(center=vp_box.center)
        self.screen.blit(vp_text, vp_rect)

        vp_label = self.tiny_font.render("VP", True, (0, 0, 0))
        self.screen.blit(vp_label, (vp_box.x + 13, vp_box.bottom + 2))

        y = rect.y + 54
        x = rect.x + 14

        resource_counts = [
            ("brick", player.resources["brick"]),
            ("lumber", player.resources["lumber"]),
            ("wool", player.resources["wool"]),
            ("grain", player.resources["grain"]),
            ("ore", player.resources["ore"]),
        ]

        for i, (resource, count) in enumerate(resource_counts):
            mini = pygame.Rect(x + i * 52, y, 42, 46)
            pygame.draw.rect(self.screen, self.terrain_colors[resource], mini, border_radius=4)
            pygame.draw.rect(self.screen, (50, 50, 50), mini, 2, border_radius=4)

            count_text = self.small_font.render(str(count), True, (0, 0, 0))
            count_rect = count_text.get_rect(center=(mini.centerx, mini.centery + 5))
            self.screen.blit(count_text, count_rect)

            label_text = self.tiny_font.render(resource[:3], True, (0, 0, 0))
            label_rect = label_text.get_rect(center=(mini.centerx, mini.y + 10))
            self.screen.blit(label_text, label_rect)

        road_count = self.get_player_piece_count(player, "roads")
        settlement_count = self.get_player_piece_count(player, "settlements")
        city_count = self.get_player_piece_count(player, "cities")
        dev_total = sum(player.development_cards.values())
        knights = getattr(player, "played_knights", 0)

        stats_y = rect.y + 116

        stats = [
            f"Roads: {road_count}",
            f"Settlements: {settlement_count}",
            f"Cities: {city_count}",
        ]

        for i, stat in enumerate(stats):
            surface = self.small_font.render(stat, True, (0, 0, 0))
            self.screen.blit(surface, (rect.x + 14 + i * 92, stats_y))

        dev_text = self.small_font.render(f"Dev: {dev_total}   Knights: {knights}", True, (0, 0, 0))
        self.screen.blit(dev_text, (rect.x + 14, rect.y + 142))

        if self.game_state.current_player_id == player.id:
            turn_marker = self.small_font.render("Current turn", True, (0, 0, 0))
            self.screen.blit(turn_marker, (rect.x + 14, rect.y + 166))

    # -------------------------
    # Context popup drawing
    # -------------------------

    def draw_context_popup(self) -> None:
        if not self.context_popup_rects or self.context_popup_anchor is None:
            return

        anchor_x, anchor_y = self.context_popup_anchor

        background = None
        for rect in self.context_popup_rects.values():
            if background is None:
                background = rect.copy()
            else:
                background.union_ip(rect)

        if background is None:
            return

        background = background.inflate(14, 14)
        pygame.draw.rect(self.screen, (238, 233, 224), background, border_radius=7)
        pygame.draw.rect(self.screen, (45, 45, 45), background, 2, border_radius=7)

        pygame.draw.line(
            self.screen,
            (45, 45, 45),
            (background.centerx, background.bottom),
            (anchor_x, anchor_y),
            2,
        )

        for action, rect in self.context_popup_rects.items():
            available = self.context_action_available(action)

            if available:
                color = (110, 210, 235)
                border = (30, 110, 140)
            else:
                color = (180, 180, 180)
                border = (90, 90, 90)

            if action == "build_city":
                color = (150, 120, 220) if available else (180, 180, 180)
                border = (70, 45, 140) if available else (90, 90, 90)

            if action == "build_settlement":
                color = (100, 190, 110) if available else (180, 180, 180)
                border = (30, 120, 40) if available else (90, 90, 90)

            if action == "build_road":
                color = (180, 130, 90) if available else (180, 180, 180)
                border = (120, 70, 30) if available else (90, 90, 90)

            pygame.draw.rect(self.screen, color, rect, border_radius=6)
            pygame.draw.rect(self.screen, (255, 255, 255), rect, 2, border_radius=6)
            pygame.draw.rect(self.screen, border, rect, 2, border_radius=6)

            icon = self.get_context_action_icon(action)
            icon_surface = self.medium_font.render(icon, True, (0, 0, 0))
            icon_rect = icon_surface.get_rect(center=(rect.centerx, rect.centery - 6))
            self.screen.blit(icon_surface, icon_rect)

            label = self.get_context_action_label(action)
            label_surface = self.tiny_font.render(label, True, (0, 0, 0))
            label_rect = label_surface.get_rect(center=(rect.centerx, rect.bottom - 10))
            self.screen.blit(label_surface, label_rect)

            if not available:
                pygame.draw.line(self.screen, (150, 0, 0), rect.topleft, rect.bottomright, 4)
                pygame.draw.line(self.screen, (150, 0, 0), rect.topright, rect.bottomleft, 4)

    def open_intersection_popup(self, intersection_id: int) -> None:
        intersection = self.board.get_intersection(intersection_id)
        x, y = self.board_to_screen(intersection.x, intersection.y)

        self.selected_intersection_id = intersection_id
        self.selected_edge_id = None
        self.context_popup_kind = "intersection"
        self.context_popup_anchor = (x, y)
        self.context_popup_rects = {}

        button_w = 72
        button_h = 58

        popup_x = max(10, min(self.right_panel_x - 160, x - 80))
        popup_y = max(10, y - 94)

        if self.game_state.phase == "initial_setup":
            self.context_popup_rects["build_settlement"] = pygame.Rect(popup_x, popup_y, button_w, button_h)
            self.game_state.status_text = f"Confirm settlement at intersection {intersection_id}."
            return

        if intersection.owner == 0 and intersection.building == "settlement":
            self.context_popup_rects["build_city"] = pygame.Rect(popup_x, popup_y, button_w, button_h)
            self.game_state.status_text = f"Confirm city upgrade at intersection {intersection_id}."
            return

        self.context_popup_rects["build_settlement"] = pygame.Rect(popup_x, popup_y, button_w, button_h)
        self.game_state.status_text = f"Confirm settlement at intersection {intersection_id}."

    def open_edge_popup(self, edge_id: int) -> None:
        edge = self.board.get_edge(edge_id)
        a = self.board.get_intersection(edge.intersection_a_id)
        b = self.board.get_intersection(edge.intersection_b_id)

        ax, ay = self.board_to_screen(a.x, a.y)
        bx, by = self.board_to_screen(b.x, b.y)

        x = (ax + bx) // 2
        y = (ay + by) // 2

        self.selected_edge_id = edge_id
        self.selected_intersection_id = None
        self.context_popup_kind = "edge"
        self.context_popup_anchor = (x, y)
        self.context_popup_rects = {}

        button_w = 72
        button_h = 58

        popup_x = max(10, min(self.right_panel_x - 100, x - 36))
        popup_y = max(10, y - 94)

        self.context_popup_rects["build_road"] = pygame.Rect(popup_x, popup_y, button_w, button_h)
        self.game_state.status_text = f"Confirm road at edge {edge_id}."

    def clear_context_popup(self) -> None:
        self.context_popup_rects = {}
        self.context_popup_anchor = None
        self.context_popup_kind = None

    def context_action_available(self, action: str) -> bool:
        if getattr(self.game_state, "must_discard", False):
            return False

        if self.game_state.must_move_robber:
            return False

        if self.game_state.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            return False

        if self.selected_intersection_id is not None:
            if self.game_state.phase == "initial_setup":
                step = self.game_state.get_initial_step()

                if step is None:
                    return False

                player_id, expected_action, _ = step

                return (
                    player_id == 0
                    and expected_action == "settlement"
                    and action == "build_settlement"
                    and can_place_initial_settlement(self.board, self.selected_intersection_id)
                )

            if self.game_state.current_player_id != 0:
                return False

            if action == "build_settlement":
                return (
                    self.game_state.phase == "normal"
                    and self.game_state.has_rolled
                    and can_build_settlement(
                        self.board,
                        self.game_state.get_player(0),
                        self.selected_intersection_id,
                    )
                )

            if action == "build_city":
                return (
                    self.game_state.phase == "normal"
                    and self.game_state.has_rolled
                    and can_build_city(
                        self.board,
                        self.game_state.get_player(0),
                        self.selected_intersection_id,
                    )
                )

        if self.selected_edge_id is not None:
            if self.game_state.phase == "initial_setup":
                step = self.game_state.get_initial_step()

                if step is None:
                    return False

                player_id, expected_action, _ = step
                pending_settlement = self.game_state.pending_initial_settlement_id

                return (
                    player_id == 0
                    and expected_action == "road"
                    and action == "build_road"
                    and pending_settlement is not None
                    and can_place_initial_road(
                        self.board,
                        self.selected_edge_id,
                        pending_settlement,
                    )
                )

            if self.game_state.current_player_id != 0:
                return False

            if action == "build_road":
                if self.game_state.selected_action == "road_building_dev":
                    return can_build_free_road(
                        self.board,
                        self.game_state.get_player(0),
                        self.selected_edge_id,
                    )

                return (
                    self.game_state.phase == "normal"
                    and self.game_state.has_rolled
                    and can_build_road(
                        self.board,
                        self.game_state.get_player(0),
                        self.selected_edge_id,
                    )
                )

        return False

    def get_context_action_icon(self, action: str) -> str:
        if action == "build_settlement":
            return "S"

        if action == "build_city":
            return "C"

        if action == "build_road":
            return "R"

        return "?"

    def get_context_action_label(self, action: str) -> str:
        if action == "build_settlement":
            return "Settle"

        if action == "build_city":
            return "City"

        if action == "build_road":
            return "Road"

        return "Action"

    def handle_context_popup_click(self, mouse_pos: tuple[int, int]) -> bool:
        for action, rect in self.context_popup_rects.items():
            if not rect.collidepoint(mouse_pos):
                continue

            if not self.context_action_available(action):
                self.game_state.status_text = f"Cannot {self.get_context_action_label(action).lower()} there."
                return True

            if action == "build_settlement" and self.selected_intersection_id is not None:
                if self.game_state.phase == "initial_setup":
                    self.game_state.handle_intersection_click(self.selected_intersection_id)
                else:
                    self.game_state.selected_action = "build_settlement"
                    self.game_state.handle_intersection_click(self.selected_intersection_id)

            elif action == "build_city" and self.selected_intersection_id is not None:
                self.game_state.selected_action = "build_city"
                self.game_state.handle_intersection_click(self.selected_intersection_id)

            elif action == "build_road" and self.selected_edge_id is not None:
                if self.game_state.phase == "initial_setup":
                    self.game_state.handle_edge_click(self.selected_edge_id)
                else:
                    if self.game_state.selected_action != "road_building_dev":
                        self.game_state.selected_action = "build_road"

                    self.game_state.handle_edge_click(self.selected_edge_id)

            self.clear_context_popup()
            self.auto_run_bot_if_needed()
            return True

        return False

    # -------------------------
    # Development-card click handling
    # -------------------------

    def handle_development_card_click(self, mouse_pos: tuple[int, int]) -> bool:
        for card_type, rect in self.dev_card_rects.items():
            if not rect.collidepoint(mouse_pos):
                continue

            if card_type == "victory_point":
                self.game_state.status_text = "Victory point cards count automatically."
                return True

            if not self.dev_card_is_playable(card_type):
                self.game_state.play_development_card(0, card_type)
                return True

            self.cancel_trade_mode()
            self.clear_context_popup()
            self.selected_robber_tile_id = None

            self.game_state.play_development_card(0, card_type)
            return True

        return False

    def handle_development_choice_click(self, mouse_pos: tuple[int, int]) -> bool:
        selected_action = getattr(self.game_state, "selected_action", None)

        if selected_action not in ("year_of_plenty_choice", "monopoly_choice"):
            return False

        for resource, rect in self.resource_choice_rects.items():
            if not rect.collidepoint(mouse_pos):
                continue

            if selected_action == "year_of_plenty_choice":
                self.game_state.choose_year_of_plenty_resource(0, resource)
                return True

            if selected_action == "monopoly_choice":
                self.game_state.play_monopoly_card(0, resource)
                return True

        return False

    def dev_card_is_playable(self, card_type: str) -> bool:
        if card_type == "victory_point":
            return False

        if self.game_state.phase != "normal":
            return False

        if self.game_state.current_player_id != 0:
            return False

        if getattr(self.game_state, "must_discard", False):
            return False

        if self.game_state.must_move_robber:
            return False

        if self.game_state.selected_action in ("road_building_dev", "year_of_plenty_choice", "monopoly_choice"):
            return False

        player = self.game_state.get_player(0)
        self.game_state.ensure_development_fields(player)

        if player.has_played_development_card_this_turn:
            return False

        return self.game_state.playable_development_card_count(0, card_type) > 0

    # -------------------------
    # Dice drawing
    # -------------------------

    def draw_die(self, x: int, y: int, value: int | None, size: int = 42) -> None:
        die_rect = pygame.Rect(x, y, size, size)
        pygame.draw.rect(self.screen, (255, 255, 255), die_rect, border_radius=6)
        pygame.draw.rect(self.screen, (0, 0, 0), die_rect, 2, border_radius=6)

        if value is None:
            dash = self.small_font.render("-", True, (0, 0, 0))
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

        pip_radius = max(3, size // 10)

        for px, py in pip_positions[value]:
            pip_x = int(x + px * size)
            pip_y = int(y + py * size)
            pygame.draw.circle(self.screen, (0, 0, 0), (pip_x, pip_y), pip_radius)

    # -------------------------
    # Log helpers
    # -------------------------

    def update_gui_log(self) -> None:
        current_status = getattr(self.game_state, "status_text", "")

        if current_status and current_status != self.last_seen_status_text:
            self.gui_log.append(current_status)
            self.last_seen_status_text = current_status

        external_logs = self.get_external_log_lines()

        for line in external_logs:
            if line and line not in self.gui_log:
                self.gui_log.append(line)

        if len(self.gui_log) > 80:
            self.gui_log = self.gui_log[-80:]

    def get_external_log_lines(self) -> list[str]:
        possible_names = ["game_log", "event_log", "action_log", "history", "log"]

        for name in possible_names:
            value = getattr(self.game_state, name, None)

            if isinstance(value, list):
                return [str(item) for item in value[-20:]]

        return []

    def wrap_text(self, text: str, max_chars: int) -> list[str]:
        words = text.split()
        lines = []
        current = ""

        for word in words:
            if len(current) + len(word) + 1 <= max_chars:
                if current:
                    current += " "
                current += word
            else:
                if current:
                    lines.append(current)
                current = word

        if current:
            lines.append(current)

        if not lines:
            lines.append("")

        return lines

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
        if self.handle_context_popup_click(mouse_pos):
            return

        if self.handle_development_choice_click(mouse_pos):
            return

        if self.handle_development_card_click(mouse_pos):
            return

        if self.handle_resource_card_click(mouse_pos):
            return

        for action, rect in self.buttons.items():
            if rect.collidepoint(mouse_pos):
                self.handle_button_click(action)
                return

        if self.is_ui_area(mouse_pos):
            self.clear_context_popup()
            return

        if getattr(self.game_state, "must_discard", False):
            self.game_state.status_text = "Discard cards before taking board actions."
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
                self.clear_context_popup()

                self.game_state.status_text = (
                    f"Selected tile {clicked_tile} for robber. "
                    f"Click Robber to confirm."
                )
                return

            self.game_state.status_text = "Click a tile, then click Robber."
            return

        clicked_intersection = self.find_clicked_intersection(mouse_pos)

        if clicked_intersection is not None:
            self.open_intersection_popup(clicked_intersection)
            return

        clicked_edge = self.find_clicked_edge(mouse_pos)

        if clicked_edge is not None:
            self.open_edge_popup(clicked_edge)
            return

        self.clear_context_popup()
        self.game_state.status_text = "Clicked empty space."

    def is_ui_area(self, mouse_pos: tuple[int, int]) -> bool:
        return (
            mouse_pos[0] >= self.right_panel_x
            or self.bottom_hud_rect.collidepoint(mouse_pos)
        )

    def handle_button_click(self, action: str) -> None:
        if not self.button_is_available(action):
            if action == "roll_dice":
                self.game_state.status_text = "You cannot roll right now."
            elif action == "next_move":
                self.game_state.status_text = "You cannot end your turn right now."
            elif action == "place_robber":
                self.game_state.status_text = "Select a robber tile first."
            elif action == "trade":
                self.game_state.status_text = "You must roll before trading."
            elif action == "buy_development_card":
                self.game_state.buy_development_card(0)
            elif action == "confirm_discard":
                selected_total = sum(self.discard_selection.values())
                required = getattr(self.game_state, "discard_required_count", 0)
                self.game_state.status_text = f"Select exactly {required} card(s). Currently selected {selected_total}."
            else:
                self.game_state.status_text = "That action is not available right now."

            return

        self.clear_context_popup()

        if action == "confirm_discard":
            success = self.game_state.discard_selected_resources(
                player_id=0,
                selected_discards=self.discard_selection,
            )

            if success:
                self.discard_selection = {resource: 0 for resource in self.resource_types}

            return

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
            self.trade_mode = True
            self.trade_give_resource = None
            self.trade_receive_resource = None
            self.trade_selected_count = 0
            self.receive_card_rects = {}
            self.game_state.selected_action = "trade"
            self.game_state.status_text = "Trade mode: click the cards to give."

        elif action == "buy_development_card":
            self.cancel_trade_mode()
            self.game_state.buy_development_card(0)

    def confirm_place_robber(self) -> None:
        if not self.game_state.must_move_robber:
            self.game_state.status_text = "Robber does not need to be moved right now."
            return

        if getattr(self.game_state, "must_discard", False):
            self.game_state.status_text = "Discard cards before moving the robber."
            return

        if self.selected_robber_tile_id is None:
            self.game_state.status_text = "Select a tile first, then click Robber."
            return

        success = self.game_state.move_robber(
            player_id=self.game_state.current_player_id,
            tile_id=self.selected_robber_tile_id,
        )

        if success:
            self.selected_robber_tile_id = None
            self.auto_run_bot_if_needed()

    def handle_resource_card_click(self, mouse_pos: tuple[int, int]) -> bool:
        human = self.game_state.get_player(0)

        if self.trade_mode and self.trade_give_resource is not None:
            ratio = self.game_state.get_player_trade_ratio(0, self.trade_give_resource)

            if self.trade_selected_count >= ratio:
                for resource, rect in self.receive_card_rects.items():
                    if rect.collidepoint(mouse_pos):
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

        for resource, rect in self.resource_card_rects.items():
            if not rect.collidepoint(mouse_pos):
                continue

            if getattr(self.game_state, "must_discard", False):
                selected_total = sum(self.discard_selection.values())

                if selected_total >= self.game_state.discard_required_count:
                    self.game_state.status_text = "You already selected enough cards. Click Discard."
                    return True

                if self.discard_selection[resource] >= human.resources[resource]:
                    self.game_state.status_text = f"No more {resource} available to select."
                    return True

                self.discard_selection[resource] += 1
                remaining = self.game_state.get_discard_remaining_count(self.discard_selection)

                if remaining == 0:
                    self.game_state.status_text = "Discard selection ready. Click Discard."
                else:
                    self.game_state.status_text = f"Select {remaining} more card(s) to discard."

                return True

            if self.trade_mode:
                if self.trade_give_resource is None:
                    self.trade_give_resource = resource
                    self.trade_selected_count = 1
                    ratio = self.game_state.get_player_trade_ratio(0, resource)

                    if ratio == 1:
                        self.game_state.status_text = "Choose resource to receive."
                    else:
                        self.game_state.status_text = (
                            f"Selected 1/{ratio} {resource}. "
                            f"Click more {resource} to give."
                        )

                    return True

                if resource != self.trade_give_resource:
                    self.game_state.status_text = (
                        f"Bank trades must use the same resource. "
                        f"Keep selecting {self.trade_give_resource}."
                    )
                    return True

                ratio = self.game_state.get_player_trade_ratio(0, resource)

                if self.trade_selected_count >= ratio:
                    self.game_state.status_text = "Now choose resource to receive."
                    return True

                if self.trade_selected_count >= human.resources[resource]:
                    self.game_state.status_text = f"You do not have more {resource} to select."
                    return True

                self.trade_selected_count += 1

                if self.trade_selected_count >= ratio:
                    self.game_state.status_text = "Enough cards selected. Choose resource to receive."
                else:
                    self.game_state.status_text = (
                        f"Selected {self.trade_selected_count}/{ratio} {resource}."
                    )

                return True

        return False

    def handle_next_move(self) -> None:
        if self.game_state.phase == "initial_setup":
            self.game_state.status_text = "Finish initial setup first."
            return

        if self.game_state.current_player_id != 0:
            self.game_state.status_text = "It is not your turn."
            return

        if getattr(self.game_state, "must_discard", False):
            self.game_state.status_text = "Discard cards before ending your turn."
            return

        if self.game_state.must_move_robber:
            self.game_state.status_text = "Place the robber before ending your turn."
            return

        if self.game_state.selected_action in ("road_building_dev", "year_of_plenty_choice", "monopoly_choice"):
            self.game_state.status_text = "Finish your development card action before ending your turn."
            return

        self.game_state.end_turn()
        self.auto_run_bot_if_needed()

    def auto_run_bot_if_needed(self) -> None:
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
        self.trade_selected_count = 0
        self.receive_card_rects = {}

        if self.game_state.selected_action == "trade":
            self.game_state.selected_action = None

    def button_is_available(self, action: str) -> bool:
        if action == "confirm_discard":
            if not getattr(self.game_state, "must_discard", False):
                return False

            selected_total = sum(self.discard_selection.values())
            return selected_total == self.game_state.discard_required_count

        if getattr(self.game_state, "must_discard", False):
            return action == "confirm_discard"

        if self.game_state.selected_action in ("year_of_plenty_choice", "monopoly_choice", "road_building_dev"):
            return action == "place_robber" and self.game_state.must_move_robber and self.selected_robber_tile_id is not None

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

        if action == "trade":
            return (
                self.game_state.phase == "normal"
                and self.game_state.current_player_id == 0
                and self.game_state.has_rolled
                and not self.game_state.must_move_robber
            )

        if action == "buy_development_card":
            if not hasattr(self.game_state, "can_buy_development_card"):
                return False

            old_status = self.game_state.status_text
            can_buy = self.game_state.can_buy_development_card(0)
            self.game_state.status_text = old_status
            return can_buy

        return True

    # -------------------------
    # Utility helpers
    # -------------------------

    def truncate_text(self, text: str, max_chars: int) -> str:
        if text is None:
            return ""

        if len(text) <= max_chars:
            return text

        return text[: max_chars - 3] + "..."

    def get_selected_label(self) -> str:
        if getattr(self.game_state, "must_discard", False):
            selected_total = sum(self.discard_selection.values())
            required = self.game_state.discard_required_count
            return f"Discard {selected_total}/{required}"

        if self.game_state.selected_action == "road_building_dev":
            remaining = getattr(self.game_state, "free_roads_remaining", 0)
            return f"Free roads {remaining}"

        if self.game_state.selected_action == "year_of_plenty_choice":
            selected = len(getattr(self.game_state, "pending_year_of_plenty_choices", []))
            return f"Year of Plenty {selected}/2"

        if self.game_state.selected_action == "monopoly_choice":
            return "Monopoly choice"

        if self.selected_intersection_id is not None:
            return f"Intersection {self.selected_intersection_id}"

        if self.selected_edge_id is not None:
            return f"Edge {self.selected_edge_id}"

        if self.selected_robber_tile_id is not None:
            return f"Robber tile {self.selected_robber_tile_id}"

        selected_action = getattr(self.game_state, "selected_action", None)

        if selected_action:
            return selected_action.replace("_", " ")

        return "None"

    def get_player_piece_count(self, player, piece_type: str) -> int:
        player_id = getattr(player, "id", None)

        if piece_type == "roads":
            value = getattr(player, "roads", None)
            if isinstance(value, list):
                return len(value)

            if player_id is not None:
                return sum(1 for edge in self.board.edges if edge.owner == player_id)

        if piece_type == "settlements":
            value = getattr(player, "settlements", None)
            if isinstance(value, list):
                return len(value)

            if player_id is not None:
                return sum(
                    1
                    for intersection in self.board.intersections
                    if intersection.owner == player_id and intersection.building == "settlement"
                )

        if piece_type == "cities":
            value = getattr(player, "cities", None)
            if isinstance(value, list):
                return len(value)

            if player_id is not None:
                return sum(
                    1
                    for intersection in self.board.intersections
                    if intersection.owner == player_id and intersection.building == "city"
                )

        return 0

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

                    if not self.is_ui_area(mouse_pos):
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