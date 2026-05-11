import random

from src.board import Board
from src.player import Player
from src.rules import (
    BUILD_COSTS,
    RESOURCE_TYPES,
    DEVELOPMENT_CARD_TYPES,
    can_place_initial_settlement,
    can_place_initial_road,
    can_build_settlement,
    can_build_road,
    can_build_free_road,
    can_build_city,
    can_buy_development_card as rules_can_buy_development_card,
    can_play_development_card as rules_can_play_development_card,
    are_valid_year_of_plenty_choices,
    is_valid_monopoly_choice,
)


DEV_CARD_COST = BUILD_COSTS["development_card"]


class GameState:
    """
    Stores the current playable Catan state.

    Board = physical board.
    GameState = current game progress, resources, turns, dice, actions, ownership,
    bank trading, robber behavior, exact human discard behavior, and development cards.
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

        # Human discard state after a 7.
        self.must_discard = False
        self.discard_pending_player_id: int | None = None
        self.discard_required_count = 0

        # Development card state.
        self.development_deck = self.create_development_deck()
        self.largest_army_owner_id: int | None = None
        self.largest_army_size = 2

        # Road Building state.
        self.free_roads_remaining = 0

        # Pending dev-card choice states for GUI.
        self.pending_year_of_plenty_player_id: int | None = None
        self.pending_year_of_plenty_choices: list[str] = []

        self.pending_monopoly_player_id: int | None = None

        for player in self.players:
            self.ensure_development_fields(player)

        # Initial Catan placement order:
        # Human settlement, Human road,
        # Bot settlement, Bot road,
        # Bot settlement, Bot road,
        # Human settlement, Human road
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

    def ensure_development_fields(self, player: Player) -> None:
        """
        Keeps compatibility even if player.py has not been updated.
        """

        if not hasattr(player, "development_cards"):
            player.development_cards = {
                "knight": 0,
                "victory_point": 0,
                "road_building": 0,
                "year_of_plenty": 0,
                "monopoly": 0,
            }

        if not hasattr(player, "new_development_cards"):
            player.new_development_cards = {
                "knight": 0,
                "victory_point": 0,
                "road_building": 0,
                "year_of_plenty": 0,
                "monopoly": 0,
            }

        if not hasattr(player, "played_knights"):
            player.played_knights = 0

        if not hasattr(player, "has_played_development_card_this_turn"):
            player.has_played_development_card_this_turn = False

    def total_development_card_count(self, player_id: int) -> int:
        player = self.get_player(player_id)
        self.ensure_development_fields(player)
        return sum(player.development_cards.values())

    def playable_development_card_count(self, player_id: int, card_type: str) -> int:
        player = self.get_player(player_id)
        self.ensure_development_fields(player)

        if card_type == "victory_point":
            return 0

        total = player.development_cards.get(card_type, 0)
        new_this_turn = player.new_development_cards.get(card_type, 0)

        return max(0, total - new_this_turn)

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
            self.must_discard = False
            self.discard_pending_player_id = None
            self.discard_required_count = 0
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

        if self.must_discard:
            self.status_text = "Discard cards before continuing."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before rolling."
            return

        die_1 = random.randint(1, 6)
        die_2 = random.randint(1, 6)
        roll = die_1 + die_2

        self.last_dice = (die_1, die_2)
        self.last_roll = roll
        self.has_rolled = True

        if roll == 7:
            self.handle_human_rolled_seven()
            return

        self.distribute_resources(roll)

        current_player = self.get_current_player()
        self.status_text = f"{current_player.name} rolled {die_1} + {die_2} = {roll}."

    def bot_roll_dice(self) -> None:
        """
        Bot dice roll.

        Bot-side 7 behavior is automated:
        all required discards are random and the bot moves the robber randomly.
        """

        if self.phase != "normal":
            self.status_text = "Dice rolling starts after initial setup."
            return

        if self.has_rolled:
            self.status_text = "Bot already rolled this turn."
            return

        if self.must_move_robber:
            self.move_robber_randomly(self.current_player_id)
            return

        die_1 = random.randint(1, 6)
        die_2 = random.randint(1, 6)
        roll = die_1 + die_2

        self.last_dice = (die_1, die_2)
        self.last_roll = roll
        self.has_rolled = True

        if roll == 7:
            discard_summary = self.discard_for_robber_randomly()
            self.move_robber_randomly(self.current_player_id)

            if discard_summary:
                self.status_text = f"Bot rolled 7. {discard_summary} Bot moved the robber."
            else:
                self.status_text = "Bot rolled 7 and moved the robber."

            return

        self.distribute_resources(roll)

        current_player = self.get_current_player()
        self.status_text = f"{current_player.name} rolled {die_1} + {die_2} = {roll}."

    def handle_human_rolled_seven(self) -> None:
        """
        Handles a human rolling 7.

        Bot discards randomly if needed.
        Human chooses exact cards if they have more than 7.
        """

        bot_summary = ""

        bot = self.get_player(1)
        bot_total = bot.total_resource_count()

        if bot_total > 7:
            bot_discard_count = bot_total // 2
            bot_discarded = self.discard_random_resources(1, bot_discard_count)
            bot_summary = f" Bot discarded {bot_discard_count}: {bot_discarded}."

        human = self.get_player(0)
        human_total = human.total_resource_count()

        if human_total > 7:
            self.must_discard = True
            self.discard_pending_player_id = 0
            self.discard_required_count = human_total // 2
            self.must_move_robber = False
            self.robber_pending_player_id = self.current_player_id
            self.selected_action = None

            self.status_text = (
                f"Human rolled 7.{bot_summary} "
                f"You have {human_total} cards. Select "
                f"{self.discard_required_count} card(s) to discard."
            )
            return

        self.must_move_robber = True
        self.robber_pending_player_id = self.current_player_id
        self.status_text = f"Human rolled 7.{bot_summary} Select a tile, then click Place Robber."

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
    # Human discard behavior
    # -------------------------

    def get_discard_remaining_count(self, selected_discards: dict[str, int]) -> int:
        selected_total = sum(selected_discards.values())
        return max(0, self.discard_required_count - selected_total)

    def can_discard_selected_resources(
        self,
        player_id: int,
        selected_discards: dict[str, int],
    ) -> bool:
        if not self.must_discard:
            self.status_text = "No discard is required right now."
            return False

        if self.discard_pending_player_id != player_id:
            self.status_text = "It is not that player's discard."
            return False

        selected_total = sum(selected_discards.values())

        if selected_total != self.discard_required_count:
            self.status_text = (
                f"You must discard exactly {self.discard_required_count} card(s). "
                f"Currently selected {selected_total}."
            )
            return False

        player = self.get_player(player_id)

        for resource, amount in selected_discards.items():
            if resource not in RESOURCE_TYPES:
                self.status_text = "Invalid discard resource."
                return False

            if amount < 0:
                self.status_text = "Invalid discard amount."
                return False

            if amount > player.resources[resource]:
                self.status_text = f"You do not have enough {resource} to discard."
                return False

        return True

    def discard_selected_resources(
        self,
        player_id: int,
        selected_discards: dict[str, int],
    ) -> bool:
        """
        Discards the exact cards selected by the human in the GUI.
        After this succeeds, the human must move the robber.
        """

        if not self.can_discard_selected_resources(player_id, selected_discards):
            return False

        player = self.get_player(player_id)

        clean_discards = {
            resource: amount
            for resource, amount in selected_discards.items()
            if amount > 0
        }

        for resource, amount in clean_discards.items():
            player.resources[resource] -= amount

        self.must_discard = False
        self.discard_pending_player_id = None
        self.discard_required_count = 0

        self.must_move_robber = True
        self.robber_pending_player_id = self.current_player_id

        self.status_text = (
            f"{player.name} discarded {clean_discards}. "
            f"Select a tile, then click Place Robber."
        )

        return True

    def discard_for_robber_randomly(self) -> str:
        """
        Random discard behavior for automated bot turns.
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

    def discard_for_robber(self) -> str:
        """
        Backwards-compatible alias for older bot code.
        """

        return self.discard_for_robber_randomly()

    def discard_random_resources(self, player_id: int, discard_count: int) -> dict[str, int]:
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

    # -------------------------
    # Robber behavior
    # -------------------------

    def get_robber_tile_id(self) -> int | None:
        for tile in self.board.tiles:
            if tile.has_robber:
                return tile.id

        return None

    def move_robber(self, player_id: int, tile_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "Robber can only move during the normal game."
            return False

        if self.must_discard:
            self.status_text = "Discard cards before moving the robber."
            return False

        if not self.must_move_robber:
            self.status_text = "Robber does not need to be moved right now."
            return False

        if self.robber_pending_player_id is not None and self.robber_pending_player_id != player_id:
            self.status_text = "It is not that player's robber move."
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
    # Development cards
    # -------------------------

    def create_development_deck(self) -> list[str]:
        """
        Creates the standard base-game development card deck:
        - 14 Knight
        - 5 Victory Point
        - 2 Road Building
        - 2 Year of Plenty
        - 2 Monopoly
        """

        deck = (
            ["knight"] * 14
            + ["victory_point"] * 5
            + ["road_building"] * 2
            + ["year_of_plenty"] * 2
            + ["monopoly"] * 2
        )

        random.shuffle(deck)
        return deck

    def can_afford_cost(self, player_id: int, cost: dict[str, int]) -> bool:
        player = self.get_player(player_id)

        for resource, amount in cost.items():
            if player.resources.get(resource, 0) < amount:
                return False

        return True

    def spend_cost(self, player_id: int, cost: dict[str, int]) -> None:
        player = self.get_player(player_id)

        for resource, amount in cost.items():
            player.resources[resource] -= amount

    def can_buy_development_card(self, player_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "Development cards can only be bought during the normal game."
            return False

        if self.current_player_id != player_id:
            self.status_text = "It is not that player's turn."
            return False

        if not self.has_rolled:
            self.status_text = "You must roll dice before buying a development card."
            return False

        if self.must_discard:
            self.status_text = "Discard cards before buying a development card."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before buying a development card."
            return False

        if self.selected_action == "road_building_dev":
            self.status_text = "Finish placing free roads first."
            return False

        if not self.development_deck:
            self.status_text = "No development cards remain."
            return False

        player = self.get_player(player_id)

        if not rules_can_buy_development_card(player):
            self.status_text = "Need 1 ore, 1 grain, and 1 wool to buy a development card."
            return False

        return True

    def buy_development_card(self, player_id: int) -> bool:
        if not self.can_buy_development_card(player_id):
            return False

        player = self.get_player(player_id)
        self.ensure_development_fields(player)

        self.spend_cost(player_id, DEV_CARD_COST)

        card = self.development_deck.pop()
        player.development_cards[card] += 1
        player.new_development_cards[card] += 1

        if card == "victory_point":
            self.add_hidden_victory_point(player_id)

        self.status_text = f"{player.name} bought a development card: {self.format_development_card_name(card)}."
        return True

    def add_hidden_victory_point(self, player_id: int) -> None:
        """
        Adds the VP from a victory point development card.
        """

        player = self.get_player(player_id)
        player.victory_points += 1

    def can_play_development_card(self, player_id: int, card_type: str) -> bool:
        if self.phase != "normal":
            self.status_text = "Development cards can only be played during the normal game."
            return False

        if self.current_player_id != player_id:
            self.status_text = "It is not that player's turn."
            return False

        if self.must_discard:
            self.status_text = "Discard cards before playing a development card."
            return False

        if self.selected_action == "road_building_dev":
            self.status_text = "Finish placing free roads first."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before playing another development card."
            return False

        if card_type not in DEVELOPMENT_CARD_TYPES:
            self.status_text = "Invalid development card."
            return False

        if card_type == "victory_point":
            self.status_text = "Victory point cards are automatic and cannot be played."
            return False

        player = self.get_player(player_id)
        self.ensure_development_fields(player)

        if not rules_can_play_development_card(player, card_type):
            if player.has_played_development_card_this_turn:
                self.status_text = "You can only play one development card per turn."
            elif player.development_cards.get(card_type, 0) <= 0:
                self.status_text = f"You do not have a {self.format_development_card_name(card_type)} card."
            else:
                self.status_text = "You cannot play a development card bought this turn."
            return False

        return True

    def play_development_card(self, player_id: int, card_type: str) -> bool:
        """
        Generic entry point for GUI use.

        Knight and Road Building execute immediately into their pending board modes.
        Year of Plenty and Monopoly create resource-choice pending modes.
        Victory points are automatic.
        """

        if card_type == "knight":
            return self.play_knight_card(player_id)

        if card_type == "road_building":
            return self.play_road_building_card(player_id)

        if card_type == "year_of_plenty":
            return self.start_year_of_plenty_card(player_id)

        if card_type == "monopoly":
            return self.start_monopoly_card(player_id)

        if card_type == "victory_point":
            self.status_text = "Victory point cards count automatically."
            return False

        self.status_text = "Invalid development card."
        return False

    def consume_development_card(self, player_id: int, card_type: str) -> None:
        player = self.get_player(player_id)
        self.ensure_development_fields(player)

        player.development_cards[card_type] -= 1
        player.has_played_development_card_this_turn = True

    def play_knight_card(self, player_id: int) -> bool:
        """
        Plays a Knight card.
        The GUI should then let the player choose a robber tile.
        """

        if not self.can_play_development_card(player_id, "knight"):
            return False

        player = self.get_player(player_id)
        self.consume_development_card(player_id, "knight")

        player.played_knights += 1
        self.update_largest_army()

        self.must_move_robber = True
        self.robber_pending_player_id = player_id
        self.selected_action = None

        self.status_text = f"{player.name} played Knight. Select a tile, then click Robber."
        return True

    def play_road_building_card(self, player_id: int) -> bool:
        """
        Plays Road Building.
        The player then places up to two free roads.
        """

        if not self.can_play_development_card(player_id, "road_building"):
            return False

        player = self.get_player(player_id)
        self.consume_development_card(player_id, "road_building")

        self.selected_action = "road_building_dev"
        self.free_roads_remaining = 2

        self.status_text = f"{player.name} played Road Building. Place 2 free roads."
        return True

    def build_free_road_from_development_card(self, player_id: int, edge_id: int) -> bool:
        if self.selected_action != "road_building_dev":
            self.status_text = "Road Building is not active."
            return False

        if self.current_player_id != player_id:
            self.status_text = "It is not that player's turn."
            return False

        if self.free_roads_remaining <= 0:
            self.status_text = "No free roads remaining."
            self.selected_action = None
            return False

        player = self.get_player(player_id)

        if not can_build_free_road(self.board, player, edge_id):
            self.status_text = "Cannot place free road there."
            return False

        edge = self.board.get_edge(edge_id)
        edge.owner = player_id
        player.add_road(edge_id)

        self.free_roads_remaining -= 1

        if self.free_roads_remaining <= 0:
            self.selected_action = None
            self.status_text = f"{player.name} placed both free roads."
        else:
            self.status_text = f"{player.name} placed a free road. Place {self.free_roads_remaining} more."

        return True

    def start_year_of_plenty_card(self, player_id: int) -> bool:
        """
        Starts Year of Plenty resource-choice mode for the GUI.
        """

        if not self.can_play_development_card(player_id, "year_of_plenty"):
            return False

        self.pending_year_of_plenty_player_id = player_id
        self.pending_year_of_plenty_choices = []
        self.selected_action = "year_of_plenty_choice"

        self.status_text = "Year of Plenty: choose 2 resources."
        return True

    def choose_year_of_plenty_resource(self, player_id: int, resource: str) -> bool:
        """
        GUI helper: call this twice. The card is consumed only after the second valid choice.
        """

        if self.pending_year_of_plenty_player_id != player_id:
            self.status_text = "Year of Plenty is not active for this player."
            return False

        if resource not in RESOURCE_TYPES:
            self.status_text = "Invalid resource choice."
            return False

        self.pending_year_of_plenty_choices.append(resource)

        if len(self.pending_year_of_plenty_choices) < 2:
            self.status_text = f"Year of Plenty: selected {resource}. Choose 1 more resource."
            return True

        first_resource = self.pending_year_of_plenty_choices[0]
        second_resource = self.pending_year_of_plenty_choices[1]

        return self.play_year_of_plenty_card(player_id, first_resource, second_resource)

    def play_year_of_plenty_card(
        self,
        player_id: int,
        first_resource: str,
        second_resource: str,
    ) -> bool:
        """
        Executes Year of Plenty immediately with two chosen resources.
        The two resources may be the same.
        """

        if self.pending_year_of_plenty_player_id != player_id:
            if not self.can_play_development_card(player_id, "year_of_plenty"):
                return False

        if not are_valid_year_of_plenty_choices(first_resource, second_resource):
            self.status_text = "Invalid Year of Plenty resource choice."
            return False

        player = self.get_player(player_id)

        self.consume_development_card(player_id, "year_of_plenty")

        player.resources[first_resource] += 1
        player.resources[second_resource] += 1

        self.pending_year_of_plenty_player_id = None
        self.pending_year_of_plenty_choices = []
        self.selected_action = None

        self.status_text = (
            f"{player.name} played Year of Plenty and took "
            f"1 {first_resource} and 1 {second_resource}."
        )
        return True

    def start_monopoly_card(self, player_id: int) -> bool:
        """
        Starts Monopoly resource-choice mode for the GUI.
        """

        if not self.can_play_development_card(player_id, "monopoly"):
            return False

        self.pending_monopoly_player_id = player_id
        self.selected_action = "monopoly_choice"

        self.status_text = "Monopoly: choose a resource to take from all opponents."
        return True

    def play_monopoly_card(self, player_id: int, resource: str) -> bool:
        if self.pending_monopoly_player_id != player_id:
            if not self.can_play_development_card(player_id, "monopoly"):
                return False

        if not is_valid_monopoly_choice(resource):
            self.status_text = "Invalid monopoly resource."
            return False

        player = self.get_player(player_id)

        self.consume_development_card(player_id, "monopoly")

        total_taken = 0

        for other_player in self.players:
            if other_player.id == player_id:
                continue

            amount = other_player.resources[resource]
            other_player.resources[resource] = 0
            player.resources[resource] += amount
            total_taken += amount

        self.pending_monopoly_player_id = None
        self.selected_action = None

        self.status_text = f"{player.name} played Monopoly and took {total_taken} {resource}."
        return True

    def cancel_pending_development_choice(self) -> None:
        """
        Optional GUI helper if the user cancels a pending resource choice before consuming the card.
        """

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.selected_action = None

        self.pending_year_of_plenty_player_id = None
        self.pending_year_of_plenty_choices = []
        self.pending_monopoly_player_id = None
        self.status_text = "Cancelled development card choice."

    def update_largest_army(self) -> None:
        """
        Awards largest army to the player with at least 3 played knights
        and strictly more knights than the current largest army holder.
        """

        best_player = None
        best_knights = self.largest_army_size

        for player in self.players:
            self.ensure_development_fields(player)

            if player.played_knights >= 3 and player.played_knights > best_knights:
                best_player = player
                best_knights = player.played_knights

        if best_player is None:
            return

        if self.largest_army_owner_id == best_player.id:
            self.largest_army_size = best_knights
            return

        old_owner_id = self.largest_army_owner_id

        if old_owner_id is not None:
            old_owner = self.get_player(old_owner_id)
            old_owner.victory_points -= 2

        self.largest_army_owner_id = best_player.id
        self.largest_army_size = best_knights
        best_player.victory_points += 2

    def format_development_card_name(self, card_type: str) -> str:
        names = {
            "knight": "Knight",
            "victory_point": "Victory Point",
            "road_building": "Road Building",
            "year_of_plenty": "Year of Plenty",
            "monopoly": "Monopoly",
        }

        return names.get(card_type, card_type)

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

        if self.must_discard:
            self.status_text = "Discard cards before taking another action."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
            return

        if action in ("build_settlement", "build_road", "build_city", "buy_development_card") and not self.has_rolled:
            self.status_text = "You must roll dice before taking that action."
            return

        self.selected_action = action
        self.status_text = f"Selected action: {action}"

    def build_settlement(self, player_id: int, intersection_id: int) -> bool:
        if self.phase != "normal":
            self.status_text = "You cannot build normal settlements during setup."
            return False

        if self.must_discard:
            self.status_text = "Discard cards before building."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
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

        if self.must_discard:
            self.status_text = "Discard cards before building."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
            return False

        if self.selected_action == "road_building_dev":
            return self.build_free_road_from_development_card(player_id, edge_id)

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

        if self.must_discard:
            self.status_text = "Discard cards before building."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before building."
            return False

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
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
        if self.phase != "normal":
            self.status_text = "Trading starts after initial setup."
            return False

        if self.current_player_id != player_id:
            self.status_text = "It is not that player's turn."
            return False

        if not self.has_rolled:
            self.status_text = "You must roll dice before trading."
            return False

        if self.must_discard:
            self.status_text = "Discard cards before trading."
            return False

        if self.must_move_robber:
            self.status_text = "Move the robber before trading."
            return False

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice", "road_building_dev"):
            self.status_text = "Finish the current development card action first."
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

        if self.must_discard:
            self.status_text = "Discard cards before taking another action."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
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

        if self.must_discard:
            self.status_text = "Discard cards before taking another action."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before taking another action."
            return

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card."
            return

        if self.selected_action == "build_road" or self.selected_action == "road_building_dev":
            self.build_road(0, edge_id)
        else:
            self.status_text = f"Selected edge {edge_id}."

    # -------------------------
    # Turn handling
    # -------------------------

    def end_turn(self) -> None:
        if self.phase != "normal":
            self.status_text = "Finish initial setup first."
            return

        if self.must_discard:
            self.status_text = "Discard cards before ending your turn."
            return

        if self.must_move_robber:
            self.status_text = "Move the robber before ending your turn."
            return

        if self.selected_action == "road_building_dev":
            self.status_text = "Finish placing free roads before ending your turn."
            return

        if self.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
            self.status_text = "Finish choosing resources for the development card before ending your turn."
            return

        current_player = self.get_current_player()
        self.ensure_development_fields(current_player)

        current_player.has_played_development_card_this_turn = False
        current_player.new_development_cards = {
            "knight": 0,
            "victory_point": 0,
            "road_building": 0,
            "year_of_plenty": 0,
            "monopoly": 0,
        }

        self.selected_action = None
        self.has_rolled = False
        self.last_roll = None
        self.last_dice = None
        self.must_move_robber = False
        self.robber_pending_player_id = None
        self.must_discard = False
        self.discard_pending_player_id = None
        self.discard_required_count = 0
        self.free_roads_remaining = 0
        self.pending_year_of_plenty_player_id = None
        self.pending_year_of_plenty_choices = []
        self.pending_monopoly_player_id = None

        self.current_player_id = 1 - self.current_player_id

        next_player = self.get_current_player()
        self.ensure_development_fields(next_player)

        self.status_text = f"{next_player.name}'s turn."

    # -------------------------
    # Win condition
    # -------------------------

    def winner(self) -> Player | None:
        for player in self.players:
            if player.victory_points >= 10:
                return player

        return None