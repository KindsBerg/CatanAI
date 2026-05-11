from dataclasses import dataclass

from src.rules import (
    RESOURCE_TYPES,
    can_place_initial_settlement,
    can_place_initial_road,
    can_build_city,
    can_build_settlement,
    can_build_road,
    can_build_free_road,
)
from src.ai_eval import score_intersection, choose_best_robber_tile


@dataclass
class BotMove:
    move_type: str
    target_id: int | None = None
    card_type: str | None = None
    resource: str | None = None
    resource_2: str | None = None


def generate_legal_moves(game_state, player_id: int, include_end_turn: bool = True) -> list[BotMove]:
    """
    Generates legal moves for the given player in the current state.
    """

    moves: list[BotMove] = []

    if game_state.phase != "normal":
        return moves

    if game_state.current_player_id != player_id:
        return moves

    player = game_state.get_player(player_id)
    game_state.ensure_development_fields(player)

    board = game_state.board

    if getattr(game_state, "must_discard", False):
        return moves

    if getattr(game_state, "must_move_robber", False):
        robber_tile = choose_best_robber_tile(game_state, player_id)

        if robber_tile is not None:
            moves.append(BotMove("move_robber", target_id=robber_tile))

        return moves

    if game_state.selected_action == "road_building_dev":
        for edge in board.edges:
            if can_build_free_road(board, player, edge.id):
                moves.append(BotMove("free_road", target_id=edge.id))

        return moves

    if game_state.selected_action in ("year_of_plenty_choice", "monopoly_choice"):
        return moves

    # Cities.
    for intersection in board.intersections:
        if can_build_city(board, player, intersection.id):
            moves.append(BotMove("build_city", target_id=intersection.id))

    # Settlements.
    for intersection in board.intersections:
        if can_build_settlement(board, player, intersection.id):
            moves.append(BotMove("build_settlement", target_id=intersection.id))

    # Roads.
    for edge in board.edges:
        if can_build_road(board, player, edge.id):
            moves.append(BotMove("build_road", target_id=edge.id))

    # Development cards.
    moves.extend(generate_development_card_moves(game_state, player_id))

    # Buy development card.
    if hasattr(game_state, "can_buy_development_card"):
        old_status = game_state.status_text
        can_buy = game_state.can_buy_development_card(player_id)
        game_state.status_text = old_status

        if can_buy:
            moves.append(BotMove("buy_development_card"))

    if include_end_turn:
        moves.append(BotMove("end_turn"))

    return moves


def generate_actionable_moves(game_state, player_id: int) -> list[BotMove]:
    """
    Same as generate_legal_moves, but removes end_turn.
    Useful when you want the bot to actually do something if possible.
    """

    return [
        move
        for move in generate_legal_moves(game_state, player_id, include_end_turn=False)
        if move.move_type != "end_turn"
    ]


def generate_development_card_moves(game_state, player_id: int) -> list[BotMove]:
    player = game_state.get_player(player_id)
    game_state.ensure_development_fields(player)

    moves: list[BotMove] = []

    if getattr(player, "has_played_development_card_this_turn", False):
        return moves

    if getattr(game_state, "must_move_robber", False):
        return moves

    if getattr(game_state, "must_discard", False):
        return moves

    if game_state.selected_action in ("road_building_dev", "year_of_plenty_choice", "monopoly_choice"):
        return moves

    for card_type in ["knight", "road_building", "year_of_plenty", "monopoly"]:
        if game_state.playable_development_card_count(player_id, card_type) <= 0:
            continue

        if card_type == "knight":
            moves.append(BotMove("play_knight", card_type="knight"))

        elif card_type == "road_building":
            moves.append(BotMove("play_road_building", card_type="road_building"))

        elif card_type == "year_of_plenty":
            useful_pairs = [
                ("ore", "grain"),
                ("ore", "ore"),
                ("grain", "grain"),
                ("brick", "lumber"),
                ("grain", "wool"),
            ]

            for first, second in useful_pairs:
                moves.append(
                    BotMove(
                        "play_year_of_plenty",
                        card_type="year_of_plenty",
                        resource=first,
                        resource_2=second,
                    )
                )

        elif card_type == "monopoly":
            for resource in RESOURCE_TYPES:
                moves.append(
                    BotMove(
                        "play_monopoly",
                        card_type="monopoly",
                        resource=resource,
                    )
                )

    return moves


def generate_setup_settlement_moves(game_state, player_id: int) -> list[int]:
    step = game_state.get_initial_step()

    if step is None:
        return []

    expected_player_id, action, _ = step

    if expected_player_id != player_id:
        return []

    if action != "settlement":
        return []

    board = game_state.board

    return [
        intersection.id
        for intersection in board.intersections
        if can_place_initial_settlement(board, intersection.id)
    ]


def generate_setup_road_moves(game_state, player_id: int) -> list[int]:
    step = game_state.get_initial_step()

    if step is None:
        return []

    expected_player_id, action, _ = step

    if expected_player_id != player_id:
        return []

    if action != "road":
        return []

    board = game_state.board
    required = game_state.pending_initial_settlement_id

    return [
        edge.id
        for edge in board.edges
        if required is not None
        and can_place_initial_road(board, edge.id, required)
    ]


def choose_best_setup_settlement(game_state, player_id: int) -> int | None:
    legal = generate_setup_settlement_moves(game_state, player_id)

    if not legal:
        return None

    return max(
        legal,
        key=lambda intersection_id: score_intersection(game_state, intersection_id),
    )


def choose_best_setup_road(game_state, player_id: int) -> int | None:
    legal = generate_setup_road_moves(game_state, player_id)

    if not legal:
        return None

    board = game_state.board
    best_edge = legal[0]
    best_score = float("-inf")

    for edge_id in legal:
        edge = board.get_edge(edge_id)

        endpoint_scores = 0.0

        for intersection_id in [edge.intersection_a_id, edge.intersection_b_id]:
            intersection = board.get_intersection(intersection_id)

            if intersection.is_empty():
                endpoint_scores += score_intersection(game_state, intersection_id)

        if endpoint_scores > best_score:
            best_score = endpoint_scores
            best_edge = edge_id

    return best_edge


def split_moves_by_priority(moves: list[BotMove]) -> list[list[BotMove]]:
    """
    Groups moves by practical Catan priority.

    The bot can use this to prefer builds over low-value actions.
    """

    return [
        [move for move in moves if move.move_type == "build_city"],
        [move for move in moves if move.move_type == "build_settlement"],
        [move for move in moves if move.move_type == "free_road"],
        [move for move in moves if move.move_type == "build_road"],
        [move for move in moves if move.move_type.startswith("play_")],
        [move for move in moves if move.move_type == "buy_development_card"],
        [move for move in moves if move.move_type == "move_robber"],
    ]