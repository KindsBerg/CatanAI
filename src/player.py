from dataclasses import dataclass, field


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

    def add_resource(self, resource: str, amount: int = 1) -> None:
        if resource in self.resources:
            self.resources[resource] += amount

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

    def add_settlement(self, intersection_id: int) -> None:
        self.settlement_ids.append(intersection_id)
        self.victory_points += 1

    def add_city(self, intersection_id: int) -> None:
        if intersection_id in self.settlement_ids:
            self.settlement_ids.remove(intersection_id)

        self.city_ids.append(intersection_id)
        self.victory_points += 1
    def total_resource_count(self) -> int:
         return sum(self.resources.values())


    def remove_resource(self, resource: str, amount: int = 1) -> None:
         if resource in self.resources:
             self.resources[resource] = max(0, self.resources[resource] - amount)
    def add_road(self, edge_id: int) -> None:
        self.road_ids.append(edge_id)

    def resource_text(self) -> str:
        return (
            f"Brick: {self.resources['brick']} | "
            f"Lumber: {self.resources['lumber']} | "
            f"Wool: {self.resources['wool']} | "
            f"Grain: {self.resources['grain']} | "
            f"Ore: {self.resources['ore']}"
        )