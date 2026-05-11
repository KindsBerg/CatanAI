import random

from src.game_state import GameState
from src.rules import (
    can_place_initial_settlement,
    can_place_initial_road,
    can_build_city,
    can_build_settlement,
    can_build_road,
)


class RandomBot:
    """
    Temporary bot.

    The bot follows legal placement and resource rules.
    Later this can become minimax/heuristic.
    """

    def __init__(self, player_id: int):
        self.player_id = player_id

    def make_setup_move(self, game_state: GameState) -> None:
        step = game_state.get_initial_step()

        if step is None:
            return

        player_id, action, _ = step

        if player_id != self.player_id:
            return

        board = game_state.board

        if action == "settlement":
            legal_settlements = [
                intersection.id
                for intersection in board.intersections
                if can_place_initial_settlement(board, intersection.id)
            ]

            if not legal_settlements:
                game_state.status_text = "Bot has no legal initial settlements."
                return

            chosen = random.choice(legal_settlements)
            game_state.place_initial_settlement(self.player_id, chosen)
            return

        if action == "road":
            required = game_state.pending_initial_settlement_id

            legal_roads = [
                edge.id
                for edge in board.edges
                if required is not None
                and can_place_initial_road(board, edge.id, required)
            ]

            if not legal_roads:
                game_state.status_text = "Bot has no legal initial roads."
                return

            chosen = random.choice(legal_roads)
            game_state.place_initial_road(self.player_id, chosen)
            return

    def make_normal_turn(self, game_state: GameState) -> None:
        if game_state.current_player_id != self.player_id:
            return

        if game_state.phase != "normal":
            return

        if not game_state.has_rolled:
            game_state.bot_roll_dice()

        board = game_state.board
        player = game_state.get_player(self.player_id)

        # Try city first.
        legal_cities = [
            intersection.id
            for intersection in board.intersections
            if can_build_city(board, player, intersection.id)
        ]

        if legal_cities:
            chosen = random.choice(legal_cities)
            game_state.build_city(self.player_id, chosen)
            game_state.end_turn()
            return

        # Try settlement second.
        legal_settlements = [
            intersection.id
            for intersection in board.intersections
            if can_build_settlement(board, player, intersection.id)
        ]

        if legal_settlements:
            chosen = random.choice(legal_settlements)
            game_state.build_settlement(self.player_id, chosen)
            game_state.end_turn()
            return

        # Try road third.
        legal_roads = [
            edge.id
            for edge in board.edges
            if can_build_road(board, player, edge.id)
        ]

        if legal_roads:
            chosen = random.choice(legal_roads)
            game_state.build_road(self.player_id, chosen)
            game_state.end_turn()
            return

        game_state.status_text = "Bot rolled but had no legal builds."
        game_state.end_turn()

    def make_move(self, game_state: GameState) -> None:
        if game_state.phase == "initial_setup":
            self.make_setup_move(game_state)

        elif game_state.phase == "normal":
            self.make_normal_turn(game_state)