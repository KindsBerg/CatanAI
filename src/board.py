import math
import random
from itertools import combinations

from src.tile import Tile
from src.intersection import Intersection
from src.edge import Edge


class Board:
    """
    Represents a standard 19-tile Catan board.

    Handles:
    - 19 hex tiles
    - terrain/resource assignment
    - number token assignment
    - robber placement
    - 54 intersections/corners
    - 72 edges/road positions
    - 9 maritime ports

    Standard Catan port layout:
    - four generic 3:1 ports
    - one brick 2:1 port
    - one lumber 2:1 port
    - one wool 2:1 port
    - one grain 2:1 port
    - one ore 2:1 port

    Does not handle:
    - full turn system
    - player resources
    - dice rolling
    - settlement/road placement validation
    - trading logic
    """

    def __init__(self, randomize: bool = True, seed: int | None = None):
        self.tiles: list[Tile] = []
        self.intersections: list[Intersection] = []
        self.edges: list[Edge] = []

        if seed is not None:
            random.seed(seed)

        self._create_tiles(randomize=randomize)
        self._create_intersections()
        self._create_edges()
        self._assign_ports()

    # -------------------------
    # Tile generation
    # -------------------------

    def _create_tiles(self, randomize: bool) -> None:
        coordinates = self._standard_hex_coordinates()

        terrains = [
            "brick", "brick", "brick",
            "lumber", "lumber", "lumber", "lumber",
            "wool", "wool", "wool", "wool",
            "grain", "grain", "grain", "grain",
            "ore", "ore", "ore",
            "desert",
        ]

        numbers = [
            2,
            3, 3,
            4, 4,
            5, 5,
            6, 6,
            8, 8,
            9, 9,
            10, 10,
            11, 11,
            12,
        ]

        if randomize:
            random.shuffle(terrains)
            random.shuffle(numbers)

        number_index = 0

        for tile_id, (q, r) in enumerate(coordinates):
            terrain = terrains[tile_id]

            if terrain == "desert":
                number = None
                has_robber = True
            else:
                number = numbers[number_index]
                number_index += 1
                has_robber = False

            tile = Tile(
                id=tile_id,
                q=q,
                r=r,
                terrain=terrain,
                number=number,
                has_robber=has_robber,
            )

            self.tiles.append(tile)

    def _standard_hex_coordinates(self) -> list[tuple[int, int]]:
        """
        Axial coordinates for a radius-2 hex board.

        This creates 19 tiles:

              3 tiles
            4 tiles
          5 tiles
            4 tiles
              3 tiles
        """

        coordinates = []

        for q in range(-2, 3):
            r_min = max(-2, -q - 2)
            r_max = min(2, -q + 2)

            for r in range(r_min, r_max + 1):
                coordinates.append((q, r))

        return coordinates

    # -------------------------
    # Intersection generation
    # -------------------------

    def _create_intersections(self) -> None:
        """
        Creates all intersections/corners of the Catan board.

        This method works geometrically:
        - calculate the 6 corner positions of every hex tile
        - corners with the same position are grouped into one intersection
        - each intersection stores which tile IDs touch it

        A standard Catan board should have 54 intersections.
        """

        corner_map: dict[tuple[float, float], set[int]] = {}

        for tile in self.tiles:
            corners = self._get_tile_corner_positions(tile.q, tile.r)

            for corner in corners:
                if corner not in corner_map:
                    corner_map[corner] = set()

                corner_map[corner].add(tile.id)

        sorted_corners = sorted(
            corner_map.items(),
            key=lambda item: (item[0][1], item[0][0]),
        )

        self.intersections = []

        for intersection_id, ((x, y), tile_ids) in enumerate(sorted_corners):
            intersection = Intersection(
                id=intersection_id,
                x=x,
                y=y,
                adjacent_tile_ids=tuple(sorted(tile_ids)),
            )

            self.intersections.append(intersection)

    def _get_tile_center_position(self, q: int, r: int) -> tuple[float, float]:
        """
        Converts axial hex coordinates to 2D board coordinates.

        Uses pointy-top hex layout.
        """

        x = math.sqrt(3) * (q + r / 2)
        y = 1.5 * r

        return x, y

    def _get_tile_corner_positions(self, q: int, r: int) -> list[tuple[float, float]]:
        """
        Returns the 6 corner positions of a hex tile.

        Rounded values are used so shared corners match exactly.
        """

        center_x, center_y = self._get_tile_center_position(q, r)

        corners = []

        for corner_index in range(6):
            angle_degrees = 30 + 60 * corner_index
            angle_radians = math.radians(angle_degrees)

            corner_x = center_x + math.cos(angle_radians)
            corner_y = center_y + math.sin(angle_radians)

            corners.append((round(corner_x, 6), round(corner_y, 6)))

        return corners

    # -------------------------
    # Edge generation
    # -------------------------

    def _create_edges(self) -> None:
        """
        Creates all edges/road positions.

        An edge exists between two intersections if those intersections are
        exactly one hex-side apart.

        With hex radius 1, adjacent corners are distance 1 apart.
        A standard Catan board should have 72 edges.
        """

        self.edges = []

        edge_id = 0
        distance_tolerance = 1e-5

        for intersection_a, intersection_b in combinations(self.intersections, 2):
            distance = math.dist(
                (intersection_a.x, intersection_a.y),
                (intersection_b.x, intersection_b.y),
            )

            if abs(distance - 1.0) < distance_tolerance:
                edge = Edge(
                    id=edge_id,
                    intersection_a_id=intersection_a.id,
                    intersection_b_id=intersection_b.id,
                )

                self.edges.append(edge)

                intersection_a.connected_edge_ids.append(edge_id)
                intersection_b.connected_edge_ids.append(edge_id)

                edge_id += 1

    # -------------------------
    # Port generation
    # -------------------------

    def _assign_ports(self) -> None:
        """
        Assigns exactly 9 ports around the board:

        - 4 generic 3:1 ports
        - 1 brick 2:1 port
        - 1 lumber 2:1 port
        - 1 wool 2:1 port
        - 1 grain 2:1 port
        - 1 ore 2:1 port

        Ports are spread evenly around the outside coast.
        Port types are shuffled every game.

        Each port is attached to both intersections of a coastal edge.
        If a player builds on either intersection, that player gets access
        to that port.
        """

        # Clear old ports first.
        for intersection in self.intersections:
            intersection.port = None

        # Exactly 9 ports:
        # 4 generic, 5 specific, one of each resource.
        port_types = [
            "generic",
            "generic",
            "generic",
            "generic",
            "brick",
            "lumber",
            "wool",
            "grain",
            "ore",
        ]

        random.shuffle(port_types)

        coastal_edges = self._get_ordered_coastal_edges()

        if len(coastal_edges) < 9:
            raise ValueError(
                f"Not enough coastal edges to assign ports. Found {len(coastal_edges)}."
            )

        selected_edges = self._select_evenly_spaced_port_edges(coastal_edges, 9)

        if len(selected_edges) != 9:
            raise ValueError(f"Expected 9 port edges, got {len(selected_edges)}.")

        for port_type, edge in zip(port_types, selected_edges):
            intersection_a = self.get_intersection(edge.intersection_a_id)
            intersection_b = self.get_intersection(edge.intersection_b_id)

            intersection_a.port = port_type
            intersection_b.port = port_type

    def _get_ordered_coastal_edges(self) -> list[Edge]:
        """
        Finds coastal edges and sorts them around the outside of the board.

        A coastal edge has both endpoints on the outside of the board.
        Outside intersections touch fewer than 3 tiles.
        """

        coastal_edges_with_angles = []

        for edge in self.edges:
            intersection_a = self.get_intersection(edge.intersection_a_id)
            intersection_b = self.get_intersection(edge.intersection_b_id)

            if (
                len(intersection_a.adjacent_tile_ids) < 3
                and len(intersection_b.adjacent_tile_ids) < 3
            ):
                mid_x = (intersection_a.x + intersection_b.x) / 2
                mid_y = (intersection_a.y + intersection_b.y) / 2

                angle = math.atan2(mid_y, mid_x)

                coastal_edges_with_angles.append((angle, edge))

        coastal_edges_with_angles.sort(key=lambda item: item[0])

        return [edge for _, edge in coastal_edges_with_angles]

    def _select_evenly_spaced_port_edges(
        self,
        coastal_edges: list[Edge],
        port_count: int,
    ) -> list[Edge]:
        """
        Selects port_count edges evenly around the coast.

        For a standard board, there should be 18 coastal edges.
        Selecting 9 with spacing 2 gives evenly distributed ports.

        A random start offset changes the exact positions each game.
        """

        total_coastal_edges = len(coastal_edges)

        if port_count <= 0:
            return []

        if total_coastal_edges < port_count:
            raise ValueError("Cannot place more ports than coastal edges.")

        spacing = total_coastal_edges / port_count

        # For standard Catan this is usually 18 / 9 = 2.
        # Offset of 0 or 1 means ports alternate around the coast,
        # but the starting coastal edge changes each game.
        max_offset = max(0, int(spacing) - 1)
        start_offset = random.randint(0, max_offset)

        selected_indices: list[int] = []

        for i in range(port_count):
            index = int(start_offset + round(i * spacing)) % total_coastal_edges
            selected_indices.append(index)

        # Remove duplicates while preserving order.
        selected_indices = list(dict.fromkeys(selected_indices))

        # If rounding somehow caused fewer than needed, fill with the most spread-out
        # unused candidates.
        if len(selected_indices) < port_count:
            for index in range(total_coastal_edges):
                if len(selected_indices) >= port_count:
                    break

                if index not in selected_indices:
                    selected_indices.append(index)

        selected_indices = selected_indices[:port_count]

        return [coastal_edges[index] for index in selected_indices]

    # -------------------------
    # Neighbor logic
    # -------------------------

    def _tiles_are_neighbors(
        self,
        coords_a: tuple[int, int],
        coords_b: tuple[int, int],
    ) -> bool:
        q1, r1 = coords_a
        q2, r2 = coords_b

        dq = q2 - q1
        dr = r2 - r1

        neighbor_directions = [
            (1, 0),
            (1, -1),
            (0, -1),
            (-1, 0),
            (-1, 1),
            (0, 1),
        ]

        return (dq, dr) in neighbor_directions

    def get_neighbors(self, tile_id: int) -> list[Tile]:
        tile = self.get_tile(tile_id)

        neighbor_directions = [
            (1, 0),
            (1, -1),
            (0, -1),
            (-1, 0),
            (-1, 1),
            (0, 1),
        ]

        neighbors = []

        for dq, dr in neighbor_directions:
            neighbor_q = tile.q + dq
            neighbor_r = tile.r + dr

            for other_tile in self.tiles:
                if other_tile.q == neighbor_q and other_tile.r == neighbor_r:
                    neighbors.append(other_tile)
                    break

        return neighbors

    def get_adjacent_intersection_ids(self, intersection_id: int) -> list[int]:
        """
        Returns intersections directly connected by one edge.

        Useful for the Catan distance rule:
        no settlement can be placed directly next to another settlement.
        """

        intersection = self.get_intersection(intersection_id)
        adjacent_ids = []

        for edge_id in intersection.connected_edge_ids:
            edge = self.get_edge(edge_id)
            other_id = edge.get_other_intersection(intersection_id)
            adjacent_ids.append(other_id)

        return adjacent_ids

    # -------------------------
    # Getters
    # -------------------------

    def get_tile(self, tile_id: int) -> Tile:
        return self.tiles[tile_id]

    def get_intersection(self, intersection_id: int) -> Intersection:
        return self.intersections[intersection_id]

    def get_edge(self, edge_id: int) -> Edge:
        return self.edges[edge_id]

    # -------------------------
    # Debug helpers
    # -------------------------

    def get_port_summary(self) -> dict[str, int]:
        """
        Returns a count of actual ports, not port intersections.

        Since each port touches 2 intersections, this method counts unique
        coastal edges where both endpoints share the same port type.
        """

        summary = {
            "generic": 0,
            "brick": 0,
            "lumber": 0,
            "wool": 0,
            "grain": 0,
            "ore": 0,
        }

        counted_edges = set()

        for edge in self.edges:
            intersection_a = self.get_intersection(edge.intersection_a_id)
            intersection_b = self.get_intersection(edge.intersection_b_id)

            if intersection_a.port is None:
                continue

            if intersection_a.port != intersection_b.port:
                continue

            edge_key = tuple(sorted([edge.intersection_a_id, edge.intersection_b_id]))

            if edge_key in counted_edges:
                continue

            counted_edges.add(edge_key)

            if intersection_a.port in summary:
                summary[intersection_a.port] += 1

        return summary

    # -------------------------
    # Debug printing
    # -------------------------

    def print_board(self) -> None:
        print("\nCATAN BOARD")
        print("-" * 40)

        for tile in self.tiles:
            print(tile)

        print("-" * 40)

    def print_neighbors(self, tile_id: int) -> None:
        tile = self.get_tile(tile_id)
        neighbors = self.get_neighbors(tile_id)

        print(f"\nNeighbors of {tile}:")
        for neighbor in neighbors:
            print(f"  {neighbor}")

    def print_intersections(self) -> None:
        print("\nCATAN INTERSECTIONS")
        print("-" * 70)

        for intersection in self.intersections:
            print(intersection)

        print("-" * 70)
        print(f"Total intersections: {len(self.intersections)}")

    def print_edges(self) -> None:
        print("\nCATAN EDGES")
        print("-" * 70)

        for edge in self.edges:
            print(edge)

        print("-" * 70)
        print(f"Total edges: {len(self.edges)}")

    def print_ports(self) -> None:
        print("\nCATAN PORTS")
        print("-" * 70)

        for edge in self.edges:
            intersection_a = self.get_intersection(edge.intersection_a_id)
            intersection_b = self.get_intersection(edge.intersection_b_id)

            if intersection_a.port is None:
                continue

            if intersection_a.port != intersection_b.port:
                continue

            print(
                f"Port {intersection_a.port}: "
                f"Intersections {intersection_a.id} and {intersection_b.id}"
            )

        print("-" * 70)

        summary = self.get_port_summary()
        print(f"3:1 generic ports: {summary['generic']}")
        print(f"2:1 brick ports: {summary['brick']}")
        print(f"2:1 lumber ports: {summary['lumber']}")
        print(f"2:1 wool ports: {summary['wool']}")
        print(f"2:1 grain ports: {summary['grain']}")
        print(f"2:1 ore ports: {summary['ore']}")

    def print_summary(self) -> None:
        print("\nCATAN BOARD SUMMARY")
        print("-" * 40)
        print(f"Total tiles: {len(self.tiles)}")
        print(f"Total intersections: {len(self.intersections)}")
        print(f"Total edges: {len(self.edges)}")

        port_intersections = [
            intersection
            for intersection in self.intersections
            if intersection.port is not None
        ]

        port_summary = self.get_port_summary()

        print(f"Port intersections: {len(port_intersections)}")
        print(f"Generic 3:1 ports: {port_summary['generic']}")
        print(f"Brick 2:1 ports: {port_summary['brick']}")
        print(f"Lumber 2:1 ports: {port_summary['lumber']}")
        print(f"Wool 2:1 ports: {port_summary['wool']}")
        print(f"Grain 2:1 ports: {port_summary['grain']}")
        print(f"Ore 2:1 ports: {port_summary['ore']}")
        print("-" * 40)