from dataclasses import dataclass, field


RESOURCE_TYPES = ["brick", "lumber", "wool", "grain", "ore"]

DEVELOPMENT_CARD_TYPES = [
    "knight",
    "victory_point",
    "road_building",
    "year_of_plenty",
    "monopoly",
]


@dataclass
class Player:
    id: int
    name: str
    color: tuple[int, int, int]

    resources: dict[str, int] = field(default_factory=lambda: {
        "brick": 0,
        "lumber": 0,
        "wool": 0,
        "grain": 0,
        "ore": 0,
    })

    settlement_ids: list[int] = field(default_factory=list)
    city_ids: list[int] = field(default_factory=list)
    road_ids: list[int] = field(default_factory=list)

    victory_points: int = 0

    # Development cards owned by the player.
    development_cards: dict[str, int] = field(default_factory=lambda: {
        "knight": 0,
        "victory_point": 0,
        "road_building": 0,
        "year_of_plenty": 0,
        "monopoly": 0,
    })

    # Development cards bought this turn.
    # These cannot be played until the next turn.
    new_development_cards: dict[str, int] = field(default_factory=lambda: {
        "knight": 0,
        "victory_point": 0,
        "road_building": 0,
        "year_of_plenty": 0,
        "monopoly": 0,
    })

    played_knights: int = 0
    has_played_development_card_this_turn: bool = False

    # -------------------------
    # Resource helpers
    # -------------------------

    def add_resource(self, resource: str, amount: int = 1) -> None:
        if resource in self.resources:
            self.resources[resource] += amount

    def remove_resource(self, resource: str, amount: int = 1) -> None:
        if resource in self.resources:
            self.resources[resource] = max(0, self.resources[resource] - amount)

    def can_afford(self, cost: dict[str, int]) -> bool:
        for resource, amount in cost.items():
            if self.resources.get(resource, 0) < amount:
                return False

        return True

    def spend_resources(self, cost: dict[str, int]) -> None:
        if not self.can_afford(cost):
            raise ValueError(f"{self.name} cannot afford cost: {cost}")

        for resource, amount in cost.items():
            self.resources[resource] -= amount

    def total_resource_count(self) -> int:
        return sum(self.resources.values())

    def resource_text(self) -> str:
        return (
            f"Brick: {self.resources['brick']} | "
            f"Lumber: {self.resources['lumber']} | "
            f"Wool: {self.resources['wool']} | "
            f"Grain: {self.resources['grain']} | "
            f"Ore: {self.resources['ore']}"
        )

    # -------------------------
    # Board piece helpers
    # -------------------------

    def add_settlement(self, intersection_id: int) -> None:
        if intersection_id not in self.settlement_ids:
            self.settlement_ids.append(intersection_id)
            self.victory_points += 1

    def add_city(self, intersection_id: int) -> None:
        if intersection_id in self.settlement_ids:
            self.settlement_ids.remove(intersection_id)

        if intersection_id not in self.city_ids:
            self.city_ids.append(intersection_id)
            # City is worth 2 total VP.
            # Settlement was already worth 1 VP, so upgrading adds only +1.
            self.victory_points += 1

    def add_road(self, edge_id: int) -> None:
        if edge_id not in self.road_ids:
            self.road_ids.append(edge_id)

    # -------------------------
    # Development card helpers
    # -------------------------

    def add_development_card(self, card_type: str, is_new: bool = True) -> None:
        if card_type not in self.development_cards:
            return

        self.development_cards[card_type] += 1

        if is_new:
            self.new_development_cards[card_type] += 1

    def remove_development_card(self, card_type: str) -> bool:
        if card_type not in self.development_cards:
            return False

        if self.development_cards[card_type] <= 0:
            return False

        self.development_cards[card_type] -= 1
        return True

    def playable_development_card_count(self, card_type: str) -> int:
        if card_type == "victory_point":
            return 0

        if card_type not in self.development_cards:
            return 0

        total = self.development_cards[card_type]
        new_this_turn = self.new_development_cards.get(card_type, 0)

        return max(0, total - new_this_turn)

    def total_development_card_count(self) -> int:
        return sum(self.development_cards.values())

    def clear_new_development_cards(self) -> None:
        self.new_development_cards = {
            "knight": 0,
            "victory_point": 0,
            "road_building": 0,
            "year_of_plenty": 0,
            "monopoly": 0,
        }

    def development_card_text(self) -> str:
        return (
            f"Knight: {self.development_cards['knight']} | "
            f"VP: {self.development_cards['victory_point']} | "
            f"Road Building: {self.development_cards['road_building']} | "
            f"Year of Plenty: {self.development_cards['year_of_plenty']} | "
            f"Monopoly: {self.development_cards['monopoly']}"
        )