from src.rules import RESOURCE_TYPES


DICE_WEIGHTS = {
    2: 1,
    3: 2,
    4: 3,
    5: 4,
    6: 5,
    8: 5,
    9: 4,
    10: 3,
    11: 2,
    12: 1,
}


def evaluate_game_state(game_state, player_id: int) -> float:
    """
    Main evaluation function.

    Positive score = good for player_id.
    Negative score = good for opponent.
    """

    opponent_id = 1 - player_id

    player_score = evaluate_player(game_state, player_id)
    opponent_score = evaluate_player(game_state, opponent_id)

    return player_score - 0.75 * opponent_score


def evaluate_player(game_state, player_id: int) -> float:
    player = game_state.get_player(player_id)
    game_state.ensure_development_fields(player)

    score = 0.0

    # Victory points dominate.
    score += player.victory_points * 1000

    # Built pieces.
    score += len(player.city_ids) * 300
    score += len(player.settlement_ids) * 200
    score += len(player.road_ids) * 55

    # Production quality.
    score += production_score(game_state, player_id) * 25

    # Resource diversity.
    produced = produced_resource_types(game_state, player_id)
    score += len(produced) * 60

    # Expansion potential.
    score += expansion_potential_score(game_state, player_id) * 18

    # Ports.
    score += port_score(game_state, player_id)

    # Resources in hand.
    total_cards = player.total_resource_count()
    score += total_cards * 4

    score += player.resources["ore"] * 6
    score += player.resources["grain"] * 6
    score += player.resources["wool"] * 3
    score += player.resources["brick"] * 3
    score += player.resources["lumber"] * 3

    # Build readiness.
    score += build_potential_score(player)

    # Development cards.
    score += player.development_cards.get("knight", 0) * 25
    score += player.development_cards.get("road_building", 0) * 45
    score += player.development_cards.get("year_of_plenty", 0) * 55
    score += player.development_cards.get("monopoly", 0) * 60
    score += player.development_cards.get("victory_point", 0) * 150

    # Knights / largest army.
    score += getattr(player, "played_knights", 0) * 50

    if getattr(game_state, "largest_army_owner_id", None) == player_id:
        score += 300

    # Robber risk: discourage hoarding too many cards.
    if total_cards > 7:
        score -= (total_cards - 7) * 15

    return score


def production_score(game_state, player_id: int) -> float:
    board = game_state.board
    score = 0.0

    for intersection in board.intersections:
        if intersection.owner != player_id:
            continue

        multiplier = 2 if intersection.building == "city" else 1

        for tile_id in intersection.adjacent_tile_ids:
            tile = board.get_tile(tile_id)

            if tile.terrain == "desert":
                continue

            if tile.number is None:
                continue

            value = DICE_WEIGHTS.get(tile.number, 0)

            if tile.has_robber:
                score -= value * multiplier
            else:
                score += value * multiplier

    return score


def produced_resource_types(game_state, player_id: int) -> set[str]:
    board = game_state.board
    resources = set()

    for intersection in board.intersections:
        if intersection.owner != player_id:
            continue

        for tile_id in intersection.adjacent_tile_ids:
            tile = board.get_tile(tile_id)

            if tile.terrain != "desert":
                resources.add(tile.terrain)

    return resources


def port_score(game_state, player_id: int) -> float:
    player = game_state.get_player(player_id)
    produced = produced_resource_types(game_state, player_id)

    score = 0.0
    owned_buildings = player.settlement_ids + player.city_ids

    for intersection_id in owned_buildings:
        intersection = game_state.board.get_intersection(intersection_id)

        if intersection.port is None:
            continue

        if intersection.port == "generic":
            score += 40
        else:
            score += 65

            if intersection.port in produced:
                score += 35

    return score


def build_potential_score(player) -> float:
    """
    Rewards being close to useful builds.
    """

    score = 0.0
    resources = player.resources

    # Can build road.
    if resources["brick"] >= 1 and resources["lumber"] >= 1:
        score += 35

    # Can build settlement.
    if (
        resources["brick"] >= 1
        and resources["lumber"] >= 1
        and resources["wool"] >= 1
        and resources["grain"] >= 1
    ):
        score += 120

    # Can build city.
    if resources["grain"] >= 2 and resources["ore"] >= 3:
        score += 180

    # Can buy development card.
    if resources["ore"] >= 1 and resources["grain"] >= 1 and resources["wool"] >= 1:
        score += 70

    # Almost city.
    city_missing = max(0, 2 - resources["grain"]) + max(0, 3 - resources["ore"])
    if city_missing <= 2:
        score += 60

    # Almost settlement.
    settlement_missing = 0
    for resource in ["brick", "lumber", "wool", "grain"]:
        if resources[resource] <= 0:
            settlement_missing += 1

    if settlement_missing <= 1:
        score += 45

    return score


def expansion_potential_score(game_state, player_id: int) -> float:
    """
    Scores empty legal future settlement spots reachable by the player's roads.

    This makes roads valuable because they can create settlement opportunities.
    """

    from src.rules import can_build_settlement

    board = game_state.board
    player = game_state.get_player(player_id)

    score = 0.0

    for intersection in board.intersections:
        # Ignore cost because this is future potential.
        if can_build_settlement(board, player, intersection.id, ignore_cost=True):
            score += score_intersection(game_state, intersection.id)

    return score


def score_intersection(game_state, intersection_id: int) -> float:
    board = game_state.board
    intersection = board.get_intersection(intersection_id)

    score = 0.0
    resources = set()

    for tile_id in intersection.adjacent_tile_ids:
        tile = board.get_tile(tile_id)

        if tile.terrain == "desert":
            score -= 5
            continue

        resources.add(tile.terrain)

        if tile.number is not None:
            value = DICE_WEIGHTS.get(tile.number, 0)
            score += value * 4

            if tile.number in (6, 8):
                score += 8

    score += len(resources) * 5

    if "brick" in resources:
        score += 3

    if "lumber" in resources:
        score += 3

    if "grain" in resources:
        score += 4

    if "ore" in resources:
        score += 4

    return score


def score_robber_tile(game_state, player_id: int, tile_id: int) -> float:
    opponent_id = 1 - player_id
    board = game_state.board
    tile = board.get_tile(tile_id)

    score = 0.0

    if tile.number is not None:
        score += DICE_WEIGHTS.get(tile.number, 0) * 8

    for intersection in board.intersections:
        if tile_id not in intersection.adjacent_tile_ids:
            continue

        if intersection.owner == opponent_id:
            score += 35

            if intersection.building == "city":
                score += 35

        elif intersection.owner == player_id:
            score -= 45

            if intersection.building == "city":
                score -= 45

    return score


def choose_best_robber_tile(game_state, player_id: int) -> int | None:
    old_robber_tile_id = game_state.get_robber_tile_id()

    best_tile_id = None
    best_score = float("-inf")

    for tile in game_state.board.tiles:
        if tile.id == old_robber_tile_id:
            continue

        score = score_robber_tile(game_state, player_id, tile.id)

        if score > best_score:
            best_score = score
            best_tile_id = tile.id

    return best_tile_id