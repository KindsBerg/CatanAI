import random

from src.board import Board
from src.player import Player
from src.rules import (
    BUILD_COSTS,
    can_place_initial_settlement,
    can_place_initial_road,
    can_build_settlement,
    can_build_road,
    can_build_city,
)


RESOURCE_TYPES = ["brick", "lumber", "wool", "grain", "ore"]


class GameState:
    """
    Stores the current playable Catan state.

    Board = physical board.
    GameState = current game progress, resources, turns, dice, actions, ownership,
    bank trading, and robber behavior.
    """

    def __init__(self):
        self.board = Board(randomize=True, seed=42)

        self.players = [
            Player(id=0, name="Human", color=(40, 100, 230)),
            Player(id=1, name="Bot", color=(220, 60, 60)),
        ]

        self.current_player_id = 0
        self.selected_action: str | None = None

        # Game phases:
        # "initial_setup" = first settlement/road placements
        # "normal" = normal dice/build/trade/end-turn gameplay
        self.phase = "initial_setup"

        # Dice / turn state
        self.has_rolled = False
        self.last_roll: int | None = None
        self.last_dice: tuple[int, int] | None = None

        # Robber state
        self.must_move_robber = False
        self.robber_pending_player_id: int | None = None

        # Initial Catan placement order:
        # Human settlement, Human road,
        # Bot settlement, Bot road,
        # Bot settlement, Bot road,
        # Human settlement, Human road
        #
        # The boolean says whether that settlement gives starting resources.
        self.initial_steps = [
            (0, "settlement", False),
            (0, "road", False),
            (1, "settlement", False),
            (1, "road", False),
            (1, "settlement", True),
            (1, "road", False),
            (0, "settlement", True),
            (0, "road", False),
        ]

        self.initial_step_index = 0
        self.pending_initial_settlement_id: int | None = None

        self.status_text = "Initial setup: Human place your first settlement."

    # -------------------------
    # Basic getters
    # -------------------------

    def get_current_player(self) -> Player:
        return self.players[self.current_player_id]

    def get_player(self, player_id: int) -> Player:
        return self.players[player_id]

    # -------------------------
    # Initial setup
    # -------------------------

    def get_initial_step(self) -> tuple[int, str, bool] | None:
        if self.initial_step_index >= len(self.initial_steps):
            return None

        return self.initial_steps[self.initial_step_index]

    def advance_initial_step(self) -> None:
        self.initial_step_index += 1

        step = self.get_initial_step()

        if step is None:
            self.phase = "normal"
            self.current_player_id = 0
            self.selected_action = None
            self.has_rolled = False
            self.last_roll = None
            self.last_dice = None
            self.must_move_robber = False
            self.robber_pending_player_id = None
            self.pending_initial_settlement_id = None
            self.status_text = "Normal game started. Human turn: roll dice."
            return

        player_id, action, _ = step
        self.current_player_id = player_id
        player = self.get_player(player_id)

        if action == "settlement":
            self.status_text = f"Initial setup: {player.name} place settlement."
        else:
            self.status_text = f"Initial setup: {player.name} place road."

    def place_initial_settlement(self, player_id: int, intersection_id: int) -> bool:
        step = self.get_initial_step()

        if step is None:
            self.status_text = "Initial setup is already finished."
            return False

        expected_player_id, expected_action, gives_resources = step

        if player_id != expected_player_id:
            self.status_text = "It is not that player's setup move."
            return False

        if expected_action != "settlement":
            self.status_text = "You must place a road now."
            return False

        if not can_place_initial_settlement(self.board, intersection_id):
            self.status_text = f"Illegal initial settlement at intersection {intersection_id}."
            return False

        player = self.get_player(player_id)
        intersection = self.board.get_intersection(intersection_id)

        intersection.owner = player_id
        intersection.building = "settlement"

        player.add_settlement(intersection_id)

        self.pending_initial_settlement_id = intersection_id

        if gives_resources:
            self.give_initial_resources(player_id, intersection_id)

        self.status_text = f"{player.name} placed initial settlement at {intersection_id}."
        self.advance_initial_step()
        return True

    def place_initial_road(self, player_id: int, edge_id: int) -> bool:
        step = self.get_initial_step()

        if step is None:
            self.status_text = "Initial setup is already finished."
            return False

        expected_player_id, expected_action, _ = step

        if player_id != expected_player_id:
            self.status_text = "It is not that player's setup move."
            return False

        if expected_action != "road":
            self.status_text = "You must place a settlement now."
            return False

        if self.pending_initial_settlement_id is None:
            self.status_text = "Place a settlement before placing the initial road."
            return False

        if not can_place_initial_road(
            self.board,
            edge_id,
            self.pending_initial_settlement_id,
        ):
            self.status_text = "Initial road must touch the settlement just placed."
            return False

        player = self.get_player(player_id)
        edge = self.board.get_edge(edge_id)

        edge.owner = player_id
        player.add_road(edge_id)

        self.pending_initial_settlement_id = None

        self.status_text = f"{player.name} placed initial road at edge {edge_id}."
        self.advance_initial_step()
        return True

    def give_initial_resources(self, player_id: int, intersection_id: int) -> None:
        """
        In real Catan, the second initial settlement gives starting resources
        from each adjacent non-desert tile.
        """

        player = self.get_player(player_id)
        intersection = self.board.get_intersection(intersection_id)

        for tile_id in intersection.adjacent_tile_ids:
            tile = self.board.get_tile(tile_id)

            if tile.terrain != "desert":
                player.add_resource(tile.terrain, 1)

    # -------------------------
    # Dice and resources
    # -------------------------

    def roll_dice(self) -> None:
        """
        Human dice roll.
        """

        if self.phase != "normal":
            self.status_text = "Dice rolling starts after initial setup."
            return

        if self.current_player_id != 0:
            self.status_text = "It is not your turn."
            return

        if self.has_rolled:
            self.status_text = "You already rolled this turn."
            return

        die_1 = random.randint(1, 6)
        die_2 = random.randint(1, 6)
        roll = die_1 + die_2

        self.last_dice = (die_1, die_2)
        self.last_roll = roll
        self.has_rolled = True

        if roll == 7:
            discard_summary = self.discard_for_robber()
            self.must_move_robber = True
            self.robber_pending_player_id = self.current_player_id

            if discard_summary:
                self.status_text = (
                    f"Human rolled 7. {discard_summary} "
                    f"Select a tile, then click Place Robber."
                )
            else:
                self.status_text = "Human rolled 7. Select a tile, then click Place Robber."

            return

        self.distribute_resources(roll)

        current_player = self.get_current_player()
        self.status_text = f"{current_player.name} rolled {die_1} + {die_2} = {roll}."

    def bot_roll_dice(self) -> None:
        """
        Bot dice roll.
        """

        if self.phase != "normal":
            self.status_text = "Dice rolling starts after initial setup."
            return

        if self.has_rolled:
            self.status_text = "Bot already rolled this turn."
            return

        die_1 = random.randint(1, 6)
        die_2 = random.randint(1, 6)
        roll = die_1 + die_2

        self.last_dice = (die_1, die_2)
        self.last_roll = roll
        self.has_rolled = True

        if roll == 7:
            discard_summary = self.discard_for_robber()
            self.move_robber_randomly(self.current_player_id)

            if discard_summary:
                self.status_text = f"Bot rolled 7. {discard_summary} Bot moved the robber."
            else:
                self.status_text = "Bot rolled 7 and moved the robber."

            return

        self.distribute_resources(roll)

        current_player = self.get_current_player()
        self.status_text = f"{current_player.name} rolled {die_1} + {die_2} = {roll}."

    def distribute_resources(self, roll: int) -> None:
        """
        Gives resources to players based on settlements/cities touching tiles
        with the rolled number.

        The robber blocks production on the tile it occupies.
        """

        for tile in self.board.tiles:
            if tile.number != roll:
                continue

            if tile.has_robber:
                continue

            if tile.terrain == "desert":
                continue

            for intersection in self.board.intersections:
                if tile.id not in intersection.adjacent_tile_ids:
                    continue

                if intersection.owner is None:
                    continue

                player = self.get_player(intersection.owner)

                if intersection.building == "settlement":
                    player.add_resource(tile.terrain, 1)
                elif intersection.building == "city":
                    player.add_resource(tile.terrain, 2)

    # -------------------------
    # Robber behavior
    # -------------------------

    def discard_for_robber(self) -> str:
        """
        When a 7 is rolled, each player with more than 7 resource cards
        discards half, rounded down.

        This currently discards randomly.
        Later, the human can be made to choose which cards to discard.
        """

        summaries = []

        for player in self.players:
            total_cards = player.total_resource_count()

            if total_cards <= 7:
                continue

            discard_count = total_cards // 2
            discarded = self.discard_random_resources(player.id, discard_count)

            summaries.append(
                f"{player.name} discarded {discard_count} card(s): {discarded}"
            )

        return " | ".join(summaries)

    def discard_random_resources(self, player_id: int, discard_count: int) -> dict[str, int]:
        """
        Randomly discards resources from a player.
        """

        player = self.get_player(player_id)
        discarded = {resource: 0 for resource in RESOURCE_TYPES}

        for _ in range(discard_count):
            available_resources = [
                resource
                for resource in RESOURCE_TYPES
                if player.resources[resource] > 0
            ]

            if not available_resources:
                break

            chosen_resource = random.choice(available_resources)
            player.resources[chosen_resource] -= 1
            discarded[chosen_resource] += 1

        return {
            resource: amount
            for resource, amount in discarded.items()
            if amount > 0
        }

    def get_robber_tile_id(self) -> int | None:
        for tile in self.board.tiles:
            if tile.has_robber:
                return tile.id

        return None

    def move_robber(self, player_id: int, tile_id: int) -> bool:
        """
        Moves the robber to a selected tile.

        The robber cannot stay on the same tile.
        """

        if self.phase != "normal":
            self.status_text = "Robber can only move during the normal game."
            return False

        old_tile_id = self.get_robber_tile_id()

        if old_tile_id == tile_id:
            self.status_text = "Robber must move to a different tile."
            return False

        for tile in self.board.tiles:
            tile.has_robber = False

        new_tile = self.board.get_tile(tile_id)
        new_tile.has_robber = True

        stolen_text = self.steal_random_resource_from_tile(player_id, tile_id)

        self.must_move_robber = False
        self.robber_pending_player_id = None

        if stolen_text:
            self.status_text = f"Robber moved to tile {tile_id}. {stolen_text}"
        else:
            self.status_text = f"Robber moved to tile {tile_id}. No resource stolen."

        return True

    def move_robber_randomly(self, player_id: int) -> None:
        """
        Moves robber randomly for the bot.
        """

        old_tile_id = self.get_robber_tile_id()

        legal_tile_ids = [
            tile.id
            for tile in self.board.tiles
            if tile.id != old_tile_id
        ]

        if not legal_tile_ids:
            return

        chosen_tile_id = random.choice(legal_tile_ids)
        self.move_robber(player_id, chosen_tile_id)

    def steal_random_resource_from_tile(self, stealing_player_id: int, tile_id: int) -> str:
        """
        Steals 1 random resource from an opponent who has a settlement/city
        adjacent to the robber tile.

        If multiple opponents are adjacent, picks randomly.
        """

        possible_victims = []

        for intersection in self.board.intersections:
            if tile_id not in intersection.adjacent_tile_ids:
                continue

            if intersection.owner is None:
                continue

            if intersection.owner == stealing_player_id:
                continue

            victim = self.get_player(intersection.owner)

            if victim.total_resource_count() > 0:
                possible_victims.append(victim)

        if not possible_victims:
            return ""

        victim = random.choice(possible_victims)

        available_resources = [
            resource
            for resource in RESOURCE_TYPES
            if victim.resources[resource] > 0
        ]

        if not available_resources:
            return ""

        stolen_resource = random.choice(available_resources)

        victim.resources[stolen_resource] -= 1

        thief = self.get_player(stealing_player_id)
        thief.resources[stolen_resource] += 1

        return f"{thief.name} stole 1 {stolen_resource} from {victim.name}."

    # -------------------------
    # Normal build actions
    # -------------------------

    def set_action(self, action: str) -> None:
        if self.phase == "initial_setup":
            self.status_text = "Initial setup controls the action automatically."
            return

        if self.current_player_id != 0:
            self.status_text = "It is not your turn."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if action in ("build_settlement", "build_road", "build_city") and not self.has_rolled:
            self.status_text = "You must roll dice before building."
            return

        self.selected_action = action
        self.status_text = f"Selected action: {action}"

    def build_settlement(self, player_id: int, intersection_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "You cannot build normal settlements during setup."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        player = self.get_player(player_id)

        if not can_build_settlement(self.board, player, intersection_id):
            self.status_text = (
                "Cannot build settlement there. Need brick, lumber, wool, grain, "
                "distance rule, and connection to your road."
            )
            return False

        player.spend_resources(BUILD_COSTS["settlement"])

        intersection = self.board.get_intersection(intersection_id)
        intersection.owner = player_id
        intersection.building = "settlement"

        player.add_settlement(intersection_id)
        self.status_text = f"{player.name} built settlement at {intersection_id}."
        return True

    def build_road(self, player_id: int, edge_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "You cannot build normal roads during setup."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        player = self.get_player(player_id)

        if not can_build_road(self.board, player, edge_id):
            self.status_text = (
                "Cannot build road there. Need brick + lumber and connection "
                "to your road or settlement."
            )
            return False

        player.spend_resources(BUILD_COSTS["road"])

        edge = self.board.get_edge(edge_id)
        edge.owner = player_id

        player.add_road(edge_id)
        self.status_text = f"{player.name} built road at edge {edge_id}."
        return True

    def build_city(self, player_id: int, intersection_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "You cannot build cities during setup."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        player = self.get_player(player_id)

        if not can_build_city(self.board, player, intersection_id):
            self.status_text = "Cannot build city there. Need your settlement, 2 grain, and 3 ore."
            return False

        player.spend_resources(BUILD_COSTS["city"])

        intersection = self.board.get_intersection(intersection_id)
        intersection.building = "city"

        player.add_city(intersection_id)
        self.status_text = f"{player.name} upgraded settlement {intersection_id} to a city."
        return True

    # -------------------------
    # Bank / maritime trading
    # -------------------------

    def get_player_trade_ratio(self, player_id: int, give_resource: str) -> int:
        """
        Returns the best bank trade ratio available to a player.

        Default: 4:1
        Generic port: 3:1
        Specific resource port: 2:1 for that matching resource
        """

        player = self.get_player(player_id)
        best_ratio = 4

        owned_buildings = player.settlement_ids + player.city_ids

        for intersection_id in owned_buildings:
            intersection = self.board.get_intersection(intersection_id)

            if intersection.port is None:
                continue

            if intersection.port == "generic":
                best_ratio = min(best_ratio, 3)

            elif intersection.port == give_resource:
                best_ratio = min(best_ratio, 2)

        return best_ratio

    def can_trade_with_bank(
        self,
        player_id: int,
        give_resource: str,
        receive_resource: str,
    ) -> bool:
        """
        Checks if a player can trade with the bank.
        """

        if self.phase != "normal":
            self.status_text = "Trading starts after initial setup."
            return False

        if self.current_player_id != player_id:
            self.status_text = "It is not that player's turn."
            return False

        if not self.has_rolled:
            self.status_text = "You must roll dice before trading."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before trading."
            return False

        if give_resource == receive_resource:
            self.status_text = "Choose two different resources."
            return False

        if give_resource not in RESOURCE_TYPES or receive_resource not in RESOURCE_TYPES:
            self.status_text = "Invalid resource type."
            return False

        player = self.get_player(player_id)
        ratio = self.get_player_trade_ratio(player_id, give_resource)

        if player.resources[give_resource] < ratio:
            self.status_text = f"Need {ratio} {give_resource} to trade for 1 {receive_resource}."
            return False

        return True

    def trade_with_bank(
        self,
        player_id: int,
        give_resource: str,
        receive_resource: str,
    ) -> bool:
        """
        Executes a bank trade if legal.
        """

        if not self.can_trade_with_bank(player_id, give_resource, receive_resource):
            return False

        player = self.get_player(player_id)
        ratio = self.get_player_trade_ratio(player_id, give_resource)

        player.resources[give_resource] -= ratio
        player.resources[receive_resource] += 1

        self.status_text = (
            f"{player.name} traded {ratio} {give_resource} "
            f"for 1 {receive_resource}."
        )

        return True

    # -------------------------
    # Click handlers called by GUI
    # -------------------------

    def handle_intersection_click(self, intersection_id: int) -> None:
        if self.phase == "initial_setup":
            step = self.get_initial_step()

            if step is None:
                return

            player_id, action, _ = step

            if player_id != 0:
                self.status_text = "It is the bot's setup move."
                return

            if action != "settlement":
                self.status_text = "You must place a road now."
                return

            self.place_initial_settlement(player_id, intersection_id)
            return

        if self.current_player_id != 0:
            self.status_text = "It is not your turn."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if self.selected_action == "build_settlement":
            self.build_settlement(0, intersection_id)
        elif self.selected_action == "build_city":
            self.build_city(0, intersection_id)
        else:
            self.status_text = f"Selected intersection {intersection_id}."

    def handle_edge_click(self, edge_id: int) -> None:
        if self.phase == "initial_setup":
            step = self.get_initial_step()

            if step is None:
                return

            player_id, action, _ = step

            if player_id != 0:
                self.status_text = "It is the bot's setup move."
                return

            if action != "road":
                self.status_text = "You must place a settlement now."
                return

            self.place_initial_road(player_id, edge_id)
            return

        if self.current_player_id != 0:
            self.status_text = "It is not your turn."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if self.selected_action == "build_road":
            self.build_road(0, edge_id)
        else:
            self.status_text = f"Selected edge {edge_id}."

    # -------------------------
    # Turn handling
    # -------------------------

    def end_turn(self) -> None:
        """
        Ends the current player's normal turn and switches to the other player.
        """

        if self.phase != "normal":
            self.status_text = "Finish initial setup first."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before ending your turn."
            return

        self.selected_action = None
        self.has_rolled = False
        self.last_roll = None
        self.last_dice = None
        self.must_move_robber = False
        self.robber_pending_player_id = None

        self.current_player_id = 1 - self.current_player_id

        current_player = self.get_current_player()
        self.status_text = f"{current_player.name}'s turn."

    # -------------------------
    # Win condition
    # -------------------------

    def winner(self) -> Player | None:
        for player in self.players:
            if player.victory_points >= 10:
                return player

        return None