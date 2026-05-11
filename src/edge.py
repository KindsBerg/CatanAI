from dataclasses import dataclass


@dataclass
class Edge:
    """
    Represents one edge/road position on the Catan board.

    Roads are placed on edges between two intersections.
    A standard Catan board has 72 edges.
    """

    id: int
    intersection_a_id: int
    intersection_b_id: int
    owner: int | None = None

    def is_empty(self) -> bool:
        return self.owner is None

    def connects_intersection(self, intersection_id: int) -> bool:
        return (
            self.intersection_a_id == intersection_id
            or self.intersection_b_id == intersection_id
        )

    def get_other_intersection(self, intersection_id: int) -> int:
        """
        Given one intersection ID, return the other intersection ID on this edge.
        """

        if self.intersection_a_id == intersection_id:
            return self.intersection_b_id

        if self.intersection_b_id == intersection_id:
            return self.intersection_a_id

        raise ValueError(
            f"Intersection {intersection_id} is not connected to Edge {self.id}"
        )

    def __str__(self) -> str:
        if self.owner is None:
            owner_text = "empty"
        else:
            owner_text = f"owned by Player {self.owner}"

        return (
            f"Edge {self.id:02d}: "
            f"Intersection {self.intersection_a_id} "
            f"<-> Intersection {self.intersection_b_id} "
            f"- {owner_text}"
        )