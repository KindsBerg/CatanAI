from src.board import Board
from src.player import Player


BUILD_COSTS = {
    "road": {
        "brick": 1,
        "lumber": 1,
    },
    "settlement": {
        "brick": 1,
        "lumber": 1,
        "wool": 1,
        "grain": 1,
    },
    "city": {
        "grain": 2,
        "ore": 3,
    },
}


def intersection_has_building(board: Board, intersection_id: int) -> bool:
    intersection = board.get_intersection(intersection_id)
    return intersection.owner is not None and intersection.building is not None


def settlement_distance_rule_ok(board: Board, intersection_id: int) -> bool:
    """
    Catan distance rule:
    no settlement can be placed directly next to another settlement/city.
    """

    for adjacent_id in board.get_adjacent_intersection_ids(intersection_id):
        if intersection_has_building(board, adjacent_id):
            return False

    return True


def can_place_initial_settlement(board: Board, intersection_id: int) -> bool:
    intersection = board.get_intersection(intersection_id)

    if not intersection.is_empty():
        return False

    return settlement_distance_rule_ok(board, intersection_id)


def can_place_initial_road(
    board: Board,
    edge_id: int,
    required_intersection_id: int,
) -> bool:
    """
    During setup, the road must touch the settlement just placed.
    """

    edge = board.get_edge(edge_id)

    if not edge.is_empty():
        return False

    return edge.connects_intersection(required_intersection_id)


def player_has_connection_to_intersection(
    board: Board,
    player: Player,
    intersection_id: int,
) -> bool:
    """
    A normal settlement must connect to one of the player's roads.
    """

    intersection = board.get_intersection(intersection_id)

    for edge_id in intersection.connected_edge_ids:
        edge = board.get_edge(edge_id)

        if edge.owner == player.id:
            return True

    return False


def can_build_settlement(board: Board, player: Player, intersection_id: int) -> bool:
    intersection = board.get_intersection(intersection_id)

    if not intersection.is_empty():
        return False

    if not settlement_distance_rule_ok(board, intersection_id):
        return False

    if not player_has_connection_to_intersection(board, player, intersection_id):
        return False

    if not player.can_afford(BUILD_COSTS["settlement"]):
        return False

    return True


def can_build_road(board: Board, player: Player, edge_id: int) -> bool:
    edge = board.get_edge(edge_id)

    if not edge.is_empty():
        return False

    a = board.get_intersection(edge.intersection_a_id)
    b = board.get_intersection(edge.intersection_b_id)

    # Can build from own settlement/city.
    if a.owner == player.id or b.owner == player.id:
        if player.can_afford(BUILD_COSTS["road"]):
            return True

    # Can build from own existing road.
    for connected_edge_id in a.connected_edge_ids:
        connected_edge = board.get_edge(connected_edge_id)
        if connected_edge.owner == player.id:
            if player.can_afford(BUILD_COSTS["road"]):
                return True

    for connected_edge_id in b.connected_edge_ids:
        connected_edge = board.get_edge(connected_edge_id)
        if connected_edge.owner == player.id:
            if player.can_afford(BUILD_COSTS["road"]):
                return True

    return False


def can_build_city(board: Board, player: Player, intersection_id: int) -> bool:
    intersection = board.get_intersection(intersection_id)

    if intersection.owner != player.id:
        return False

    if intersection.building != "settlement":
        return False

    if not player.can_afford(BUILD_COSTS["city"]):
        return False

    return True