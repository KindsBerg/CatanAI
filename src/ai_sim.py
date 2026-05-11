import copy

from src.ai_eval import choose_best_robber_tile
from src.ai_moves import BotMove


def clone_game_state(game_state):
    """
    Deep-copies the game state for minimax / simulation.
    """

    return copy.deepcopy(game_state)


def apply_move(game_state, move: BotMove, player_id: int) -> bool:
    """
    Applies a BotMove to the given GameState.

    This can be used on either:
    - the real game state
    - a copied simulation state
    """

    game_state.current_player_id = player_id

    if move.move_type == "end_turn":
        return True

    if move.move_type == "move_robber":
        if move.target_id is None:
            return False

        game_state.must_move_robber = True
        game_state.robber_pending_player_id = player_id
        return game_state.move_robber(player_id, move.target_id)

    if move.move_type == "build_city":
        if move.target_id is None:
            return False

        return game_state.build_city(player_id, move.target_id)

    if move.move_type == "build_settlement":
        if move.target_id is None:
            return False

        return game_state.build_settlement(player_id, move.target_id)

    if move.move_type == "build_road":
        if move.target_id is None:
            return False

        return game_state.build_road(player_id, move.target_id)

    if move.move_type == "free_road":
        if move.target_id is None:
            return False

        return game_state.build_free_road_from_development_card(player_id, move.target_id)

    if move.move_type == "buy_development_card":
        return game_state.buy_development_card(player_id)

    if move.move_type == "play_knight":
        success = game_state.play_knight_card(player_id)

        if success:
            robber_tile_id = choose_best_robber_tile(game_state, player_id)

            if robber_tile_id is not None:
                game_state.move_robber(player_id, robber_tile_id)

        return success

    if move.move_type == "play_road_building":
        success = game_state.play_road_building_card(player_id)

        if success:
            place_all_free_roads(game_state, player_id)

        return success

    if move.move_type == "play_year_of_plenty":
        if move.resource is None or move.resource_2 is None:
            return False

        return game_state.play_year_of_plenty_card(
            player_id,
            move.resource,
            move.resource_2,
        )

    if move.move_type == "play_monopoly":
        if move.resource is None:
            return False

        return game_state.play_monopoly_card(player_id, move.resource)

    return False


def simulate_move(game_state, move: BotMove, player_id: int):
    """
    Returns a copied state after applying a move.
    Returns None if the move fails.
    """

    sim_state = clone_game_state(game_state)
    success = apply_move(sim_state, move, player_id)

    if not success:
        return None

    return sim_state


def place_all_free_roads(game_state, player_id: int) -> None:
    """
    Used after Road Building dev card.
    Places up to two free roads greedily.
    """

    from src.ai_eval import evaluate_game_state
    from src.ai_moves import generate_legal_moves

    safety_counter = 0

    while (
        game_state.selected_action == "road_building_dev"
        and getattr(game_state, "free_roads_remaining", 0) > 0
        and safety_counter < 3
    ):
        moves = [
            move
            for move in generate_legal_moves(game_state, player_id, include_end_turn=False)
            if move.move_type == "free_road"
        ]

        if not moves:
            game_state.selected_action = None
            game_state.free_roads_remaining = 0
            game_state.status_text = "No legal free roads available."
            return

        best_move = None
        best_score = float("-inf")

        for move in moves:
            sim_state = clone_game_state(game_state)
            success = apply_move(sim_state, move, player_id)

            if not success:
                continue

            score = evaluate_game_state(sim_state, player_id)

            if score > best_score:
                best_score = score
                best_move = move

        if best_move is None:
            return

        apply_move(game_state, best_move, player_id)
        safety_counter += 1


def apply_move_safely(game_state, move: BotMove, player_id: int) -> tuple[bool, str]:
    """
    Debug helper.
    Applies a move and returns success + status text.
    """

    old_status = game_state.status_text
    success = apply_move(game_state, move, player_id)
    new_status = game_state.status_text

    if new_status == old_status:
        new_status = "No status change."

    return success, new_status