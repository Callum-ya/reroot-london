
from heapq import heappush, heappop
import networkx as nx


def dijkstra(graph, start, end):
    """Find the shortest route through the pedestrian graph."""

    distances = {start: 0}
    previous = {}
    queue = [(0, start)]

    while queue:
        distance, current = heappop(queue)

        if distance > distances[current]:
            continue

        if current == end:
            break

        for neighbour, edges in graph[current].items():
            length = min(edge["length"] for edge in edges.values())
            new_distance = distance + length

            if new_distance < distances.get(neighbour, float("inf")):
                distances[neighbour] = new_distance
                previous[neighbour] = current
                heappush(queue, (new_distance, neighbour))

    if end not in distances:
        raise nx.NetworkXNoPath("No walking route found.")

    route = [end]

    while route[-1] != start:
        route.append(previous[route[-1]])

    route.reverse()
    return route, distances[end]
