from src.board import Board
from src.player import Player


RESOURCE_TYPES = ["brick", "lumber", "wool", "grain", "ore"]

DEVELOPMENT_CARD_TYPES = [
    "knight",
    "victory_point",
    "road_building",
    "year_of_plenty",
    "monopoly",
]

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
    "development_card": {
        "ore": 1,
        "grain": 1,
        "wool": 1,
    },
}


# -------------------------
# Basic board helpers
# -------------------------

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


# -------------------------
# Initial setup rules
# -------------------------

def can_place_initial_settlement(board: Board, intersection_id: int) -> bool:
    """
    Setup settlement rule:
    - intersection must be empty
    - distance rule must be satisfied
    - no road connection required during setup
    """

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


# -------------------------
# Settlement / city rules
# -------------------------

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


def can_build_settlement(
    board: Board,
    player: Player,
    intersection_id: int,
    ignore_cost: bool = False,
) -> bool:
    """
    Normal settlement rule:
    - empty intersection
    - distance rule
    - connected to player's road
    - player can afford settlement unless ignore_cost=True
    """

    intersection = board.get_intersection(intersection_id)

    if not intersection.is_empty():
        return False

    if not settlement_distance_rule_ok(board, intersection_id):
        return False

    if not player_has_connection_to_intersection(board, player, intersection_id):
        return False

    if not ignore_cost and not player.can_afford(BUILD_COSTS["settlement"]):
        return False

    return True


def can_build_city(
    board: Board,
    player: Player,
    intersection_id: int,
    ignore_cost: bool = False,
) -> bool:
    """
    City rule:
    - intersection must be owned by player
    - existing building must be a settlement
    - player can afford 2 grain + 3 ore unless ignore_cost=True
    """

    intersection = board.get_intersection(intersection_id)

    if intersection.owner != player.id:
        return False

    if intersection.building != "settlement":
        return False

    if not ignore_cost and not player.can_afford(BUILD_COSTS["city"]):
        return False

    return True


# -------------------------
# Road rules
# -------------------------

def endpoint_allows_road_connection(
    board: Board,
    player: Player,
    intersection_id: int,
) -> bool:
    """
    In Catan, your road network cannot continue through an opponent's settlement/city.

    You can connect through:
    - empty intersections
    - your own settlements/cities

    You cannot connect through:
    - opponent settlements/cities
    """

    intersection = board.get_intersection(intersection_id)

    if intersection.owner is None:
        return True

    return intersection.owner == player.id


def road_connects_to_player_network(
    board: Board,
    player: Player,
    edge_id: int,
) -> bool:
    """
    Checks whether a road edge touches the player's road network
    or one of the player's settlements/cities.

    This is separated out so paid roads and free Road Building dev-card roads
    can both use the same connection logic.
    """

    edge = board.get_edge(edge_id)

    a = board.get_intersection(edge.intersection_a_id)
    b = board.get_intersection(edge.intersection_b_id)

    # Can always build from your own settlement/city.
    if a.owner == player.id or b.owner == player.id:
        return True

    # Can build from own existing road connected to endpoint A,
    # unless endpoint A is blocked by opponent building.
    if endpoint_allows_road_connection(board, player, a.id):
        for connected_edge_id in a.connected_edge_ids:
            connected_edge = board.get_edge(connected_edge_id)

            if connected_edge.owner == player.id:
                return True

    # Can build from own existing road connected to endpoint B,
    # unless endpoint B is blocked by opponent building.
    if endpoint_allows_road_connection(board, player, b.id):
        for connected_edge_id in b.connected_edge_ids:
            connected_edge = board.get_edge(connected_edge_id)

            if connected_edge.owner == player.id:
                return True

    return False


def can_build_road(
    board: Board,
    player: Player,
    edge_id: int,
    ignore_cost: bool = False,
) -> bool:
    """
    Normal road rule:
    - edge must be empty
    - edge must connect to player's road network or building
    - player can afford road unless ignore_cost=True

    ignore_cost=True is used for the Road Building development card.
    """

    edge = board.get_edge(edge_id)

    if not edge.is_empty():
        return False

    if not road_connects_to_player_network(board, player, edge_id):
        return False

    if not ignore_cost and not player.can_afford(BUILD_COSTS["road"]):
        return False

    return True


def can_build_free_road(
    board: Board,
    player: Player,
    edge_id: int,
) -> bool:
    """
    Road Building development card helper.
    Same road placement rules, but no brick/lumber cost.
    """

    return can_build_road(
        board=board,
        player=player,
        edge_id=edge_id,
        ignore_cost=True,
    )


# -------------------------
# Development card rules
# -------------------------

def can_buy_development_card(player: Player) -> bool:
    """
    Development card cost:
    - 1 ore
    - 1 grain/wheat
    - 1 wool/sheep
    """

    return player.can_afford(BUILD_COSTS["development_card"])


def can_play_development_card(
    player: Player,
    card_type: str,
) -> bool:
    """
    Generic development-card play rule.

    Victory point cards are not actively played.
    Cards bought this turn cannot be played until the next turn.
    Only one development card may be played per turn.
    """

    if card_type not in DEVELOPMENT_CARD_TYPES:
        return False

    if card_type == "victory_point":
        return False

    if getattr(player, "has_played_development_card_this_turn", False):
        return False

    development_cards = getattr(player, "development_cards", {})
    new_development_cards = getattr(player, "new_development_cards", {})

    total_owned = development_cards.get(card_type, 0)
    bought_this_turn = new_development_cards.get(card_type, 0)

    playable_amount = total_owned - bought_this_turn

    return playable_amount > 0


def can_play_knight(player: Player) -> bool:
    return can_play_development_card(player, "knight")


def can_play_road_building(player: Player) -> bool:
    return can_play_development_card(player, "road_building")


def can_play_year_of_plenty(player: Player) -> bool:
    return can_play_development_card(player, "year_of_plenty")


def can_play_monopoly(player: Player) -> bool:
    return can_play_development_card(player, "monopoly")


def is_valid_resource(resource: str) -> bool:
    return resource in RESOURCE_TYPES


def are_valid_year_of_plenty_choices(
    first_resource: str,
    second_resource: str,
) -> bool:
    """
    Year of Plenty lets the player take any two resources.
    The two resources may be the same.
    """

    return (
        first_resource in RESOURCE_TYPES
        and second_resource in RESOURCE_TYPES
    )


def is_valid_monopoly_choice(resource: str) -> bool:
    return resource in RESOURCE_TYPES


# -------------------------
# Trade helpers
# -------------------------

def can_pay_trade_ratio(
    player: Player,
    give_resource: str,
    ratio: int,
) -> bool:
    """
    Checks whether a player has enough of a resource for a bank/port trade.
    """

    if give_resource not in RESOURCE_TYPES:
        return False

    if ratio <= 0:
        return False

    return player.resources.get(give_resource, 0) >= ratio