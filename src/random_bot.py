import random

from src.game_state import GameState
from src.rules import RESOURCE_TYPES

from src.ai_eval import (
    evaluate_game_state,
    choose_best_robber_tile,
)
from src.ai_moves import (
    BotMove,
    generate_actionable_moves,
    generate_setup_settlement_moves,
    generate_setup_road_moves,
    choose_best_setup_settlement,
    choose_best_setup_road,
    split_moves_by_priority,
)
from src.ai_sim import (
    apply_move,
    simulate_move,
    place_all_free_roads,
)


class RandomBot:
    """
    Main bot class.

    The class name stays RandomBot so gui.py and game_state.py do not need to change.

    This bot now uses:
    - ai_eval.py for scoring board positions
    - ai_moves.py for legal move generation
    - ai_sim.py for applying/simulating moves

    Current behavior:
    - Picks stronger setup placements.
    - Rolls dice automatically.
    - Handles robber and discard states.
    - Builds cities, settlements, roads.
    - Buys development cards.
    - Plays usable development cards.
    - Uses scoring to choose the best move from legal options.
    """

    def __init__(self, player_id: int):
        self.player_id = player_id
        self.opponent_id = 1 - player_id

        # Keep this at 1 for now. Depth 2 can be added once action generation is stable.
        self.search_depth = 1

        # Prevent one turn from looping forever.
        self.max_actions_per_turn = 8

        # Turn this to True if you want console logs.
        self.debug = True

    # -------------------------
    # Debug helpers
    # -------------------------

    def debug_log(self, message: str) -> None:
        if self.debug:
            print(f"[BOT DEBUG] {message}")

    def describe_move(self, move: BotMove | None) -> str:
        if move is None:
            return "None"

        parts = [move.move_type]

        if move.target_id is not None:
            parts.append(f"target={move.target_id}")

        if move.card_type is not None:
            parts.append(f"card={move.card_type}")

        if move.resource is not None:
            parts.append(f"resource={move.resource}")

        if move.resource_2 is not None:
            parts.append(f"resource_2={move.resource_2}")

        return " ".join(parts)

    def log_player_resources(self, game_state: GameState) -> None:
        player = game_state.get_player(self.player_id)

        self.debug_log(
            "Resources: "
            f"brick={player.resources['brick']} "
            f"lumber={player.resources['lumber']} "
            f"wool={player.resources['wool']} "
            f"grain={player.resources['grain']} "
            f"ore={player.resources['ore']}"
        )

    # -------------------------
    # Setup phase
    # -------------------------

    def make_setup_move(self, game_state: GameState) -> None:
        step = game_state.get_initial_step()

        if step is None:
            return

        player_id, action, _ = step

        if player_id != self.player_id:
            return

        if action == "settlement":
            legal_settlements = generate_setup_settlement_moves(game_state, self.player_id)

            self.debug_log(f"Setup legal settlements: {legal_settlements}")

            if not legal_settlements:
                game_state.status_text = "Bot has no legal initial settlements."
                return

            chosen = choose_best_setup_settlement(game_state, self.player_id)

            if chosen is None:
                chosen = random.choice(legal_settlements)

            self.debug_log(f"Setup chosen settlement: {chosen}")
            game_state.place_initial_settlement(self.player_id, chosen)
            return

        if action == "road":
            legal_roads = generate_setup_road_moves(game_state, self.player_id)

            self.debug_log(f"Setup legal roads: {legal_roads}")

            if not legal_roads:
                game_state.status_text = "Bot has no legal initial roads."
                return

            chosen = choose_best_setup_road(game_state, self.player_id)

            if chosen is None:
                chosen = random.choice(legal_roads)

            self.debug_log(f"Setup chosen road: {chosen}")
            game_state.place_initial_road(self.player_id, chosen)
            return

    # -------------------------
    # Normal turn
    # -------------------------

    def make_normal_turn(self, game_state: GameState) -> None:
        if game_state.current_player_id != self.player_id:
            return

        if game_state.phase != "normal":
            return

        player = game_state.get_player(self.player_id)
        game_state.ensure_development_fields(player)

        self.debug_log("----- BOT TURN START -----")
        self.log_player_resources(game_state)

        # Roll first.
        if not game_state.has_rolled:
            game_state.bot_roll_dice()
            self.debug_log(f"Bot rolled: {game_state.last_roll}")

        # Handle required states before taking normal actions.
        self.resolve_forced_states(game_state)

        actions_taken = 0

        while actions_taken < self.max_actions_per_turn:
            if game_state.current_player_id != self.player_id:
                return

            self.resolve_forced_states(game_state)

            if game_state.selected_action in (
                "road_building_dev",
                "year_of_plenty_choice",
                "monopoly_choice",
            ):
                # These should normally be resolved immediately by ai_sim.py.
                # If not, stop safely.
                self.debug_log(f"Stopping due to pending action: {game_state.selected_action}")
                break

            move = self.choose_next_move(game_state)

            self.debug_log(f"Chosen move: {self.describe_move(move)}")

            if move is None:
                break

            success = apply_move(game_state, move, self.player_id)

            self.debug_log(f"Move success: {success} | status={game_state.status_text}")

            if not success:
                break

            actions_taken += 1

            # After playing knight or rolling 7, robber may need movement.
            self.resolve_forced_states(game_state)

            # If the bot just bought a dev card, do not instantly keep buying forever.
            # Let it maybe do another build if possible, but this prevents dev-card spam.
            if move.move_type == "buy_development_card":
                break

            # If it built a city or settlement, it is usually okay to stop.
            # This keeps turns readable and avoids spending every card instantly.
            if move.move_type in ("build_city", "build_settlement"):
                break

        self.debug_log(f"Actions taken: {actions_taken}")
        self.log_player_resources(game_state)

        if game_state.current_player_id == self.player_id:
            game_state.end_turn()

        self.debug_log("----- BOT TURN END -----")

    def resolve_forced_states(self, game_state: GameState) -> None:
        """
        Handles forced bot states:
        - discard after 7
        - move robber
        - finish free roads from Road Building
        """

        if getattr(game_state, "must_discard", False):
            self.handle_bot_discard(game_state)

        if getattr(game_state, "must_move_robber", False):
            self.move_robber_intelligently(game_state)

        if game_state.selected_action == "road_building_dev":
            place_all_free_roads(game_state, self.player_id)

    # -------------------------
    # Move choice
    # -------------------------

    def choose_next_move(self, game_state: GameState) -> BotMove | None:
        """
        Chooses the bot's next action.

        Important:
        This deliberately prefers real actions over ending the turn.
        """

        moves = generate_actionable_moves(game_state, self.player_id)

        self.debug_log(f"Actionable move count: {len(moves)}")

        if not moves:
            return None

        self.debug_move_summary(moves)

        # Use practical Catan priority groups.
        # This prevents the evaluator from choosing a weak dev-card buy over a real build.
        priority_groups = split_moves_by_priority(moves)

        for group in priority_groups:
            if not group:
                continue

            chosen = self.choose_best_scoring_move(game_state, group)

            if chosen is not None:
                return chosen

        return None

    def choose_best_scoring_move(
        self,
        game_state: GameState,
        moves: list[BotMove],
    ) -> BotMove | None:
        best_move = None
        best_score = float("-inf")

        for move in moves:
            sim_state = simulate_move(game_state, move, self.player_id)

            if sim_state is None:
                self.debug_log(f"Simulation failed: {self.describe_move(move)}")
                continue

            if self.search_depth <= 1:
                score = evaluate_game_state(sim_state, self.player_id)
            else:
                score = self.minimax(
                    sim_state,
                    depth=self.search_depth - 1,
                    maximizing_player=False,
                )

            # Small tie-breaker.
            score += random.random() * 0.001

            self.debug_log(f"Move score {score:.2f}: {self.describe_move(move)}")

            if score > best_score:
                best_score = score
                best_move = move

        if best_move is not None:
            self.debug_log(f"Best scored move: {self.describe_move(best_move)} score={best_score:.2f}")

        return best_move

    def debug_move_summary(self, moves: list[BotMove]) -> None:
        counts = {}

        for move in moves:
            counts[move.move_type] = counts.get(move.move_type, 0) + 1

        self.debug_log(f"Move summary: {counts}")

    # -------------------------
    # Minimax
    # -------------------------

    def minimax(
        self,
        game_state: GameState,
        depth: int,
        maximizing_player: bool,
    ) -> float:
        """
        Simple minimax.

        This is intentionally shallow. Catan has randomness, so once the bot is stable,
        the better future upgrade is expectiminimax or self-play tuning.
        """

        winner = game_state.winner()

        if winner is not None:
            if winner.id == self.player_id:
                return 1_000_000

            return -1_000_000

        if depth <= 0:
            return evaluate_game_state(game_state, self.player_id)

        current_player_id = self.player_id if maximizing_player else self.opponent_id

        game_state.current_player_id = current_player_id
        game_state.phase = "normal"
        game_state.has_rolled = True
        game_state.must_discard = False
        game_state.discard_pending_player_id = None
        game_state.discard_required_count = 0
        game_state.must_move_robber = False
        game_state.robber_pending_player_id = None

        moves = generate_actionable_moves(game_state, current_player_id)

        if not moves:
            return evaluate_game_state(game_state, self.player_id)

        if maximizing_player:
            best_score = float("-inf")

            for move in moves:
                sim_state = simulate_move(game_state, move, current_player_id)

                if sim_state is None:
                    continue

                score = self.minimax(
                    sim_state,
                    depth=depth - 1,
                    maximizing_player=False,
                )

                best_score = max(best_score, score)

            return best_score

        worst_score = float("inf")

        for move in moves:
            sim_state = simulate_move(game_state, move, current_player_id)

            if sim_state is None:
                continue

            score = self.minimax(
                sim_state,
                depth=depth - 1,
                maximizing_player=True,
            )

            worst_score = min(worst_score, score)

        return worst_score

    # -------------------------
    # Robber / discard helpers
    # -------------------------

    def move_robber_intelligently(self, game_state: GameState) -> None:
        tile_id = choose_best_robber_tile(game_state, self.player_id)

        if tile_id is None:
            game_state.status_text = "Bot could not find a robber tile."
            return

        self.debug_log(f"Moving robber to tile {tile_id}")
        game_state.move_robber(self.player_id, tile_id)

    def handle_bot_discard(self, game_state: GameState) -> None:
        pending_player_id = getattr(game_state, "discard_pending_player_id", None)

        if pending_player_id != self.player_id:
            return

        discard_count = getattr(game_state, "discard_required_count", 0)

        if discard_count <= 0:
            return

        player = game_state.get_player(self.player_id)

        selected_discards = {resource: 0 for resource in RESOURCE_TYPES}

        for _ in range(discard_count):
            resource_to_discard = self.choose_worst_resource_to_discard(player)

            if resource_to_discard is None:
                break

            player.resources[resource_to_discard] -= 1
            selected_discards[resource_to_discard] += 1

        game_state.must_discard = False
        game_state.discard_pending_player_id = None
        game_state.discard_required_count = 0

        game_state.must_move_robber = True
        game_state.robber_pending_player_id = self.player_id

        clean_discards = {
            resource: amount
            for resource, amount in selected_discards.items()
            if amount > 0
        }

        game_state.status_text = f"Bot discarded {discard_count}: {clean_discards}."
        self.debug_log(game_state.status_text)

    def choose_worst_resource_to_discard(self, player) -> str | None:
        """
        Discard lower-priority resources first.
        """

        available = [
            resource
            for resource in RESOURCE_TYPES
            if player.resources[resource] > 0
        ]

        if not available:
            return None

        priority = {
            "ore": 5,
            "grain": 4,
            "wool": 3,
            "brick": 2,
            "lumber": 2,
        }

        return min(
            available,
            key=lambda resource: priority.get(resource, 0),
        )

    # -------------------------
    # Backwards-compatible helpers
    # -------------------------

    def try_build_city(self, game_state: GameState) -> bool:
        moves = [
            move
            for move in generate_actionable_moves(game_state, self.player_id)
            if move.move_type == "build_city"
        ]

        move = self.choose_best_scoring_move(game_state, moves)

        if move is None:
            return False

        return apply_move(game_state, move, self.player_id)

    def try_build_settlement(self, game_state: GameState) -> bool:
        moves = [
            move
            for move in generate_actionable_moves(game_state, self.player_id)
            if move.move_type == "build_settlement"
        ]

        move = self.choose_best_scoring_move(game_state, moves)

        if move is None:
            return False

        return apply_move(game_state, move, self.player_id)

    def try_build_road(self, game_state: GameState) -> bool:
        moves = [
            move
            for move in generate_actionable_moves(game_state, self.player_id)
            if move.move_type == "build_road"
        ]

        move = self.choose_best_scoring_move(game_state, moves)

        if move is None:
            return False

        return apply_move(game_state, move, self.player_id)

    def try_play_random_development_card(self, game_state: GameState) -> bool:
        moves = [
            move
            for move in generate_actionable_moves(game_state, self.player_id)
            if move.move_type.startswith("play_")
        ]

        move = self.choose_best_scoring_move(game_state, moves)

        if move is None:
            return False

        return apply_move(game_state, move, self.player_id)

    def place_free_roads_from_dev_card(self, game_state: GameState) -> None:
        place_all_free_roads(game_state, self.player_id)

    # -------------------------
    # Entry point
    # -------------------------

    def make_move(self, game_state: GameState) -> None:
        if game_state.phase == "initial_setup":
            self.make_setup_move(game_state)

        elif game_state.phase == "normal":
            self.make_normal_turn(game_state)