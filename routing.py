from heapq import heappush, heappop
import networkx as nx


def dijkstra(graph, start, end, weight="length"):
    """Find the minimum-cost route using the chosen edge attribute."""

    distances = {start: 0.0}
    previous = {}
    queue = [(0.0, start)]

    while queue:
        distance, current = heappop(queue)

        if distance > distances[current]:
            continue

        if current == end:
            break

        for neighbour, edges in graph[current].items():

            # Select the cheapest of any parallel edges
            cost = min(
                float(edge[weight])
                for edge in edges.values()
            )

            new_distance = distance + cost

            if new_distance < distances.get(neighbour, float("inf")):
                distances[neighbour] = new_distance
                previous[neighbour] = current
                heappush(queue, (new_distance, neighbour))

    if end not in distances:
        raise nx.NetworkXNoPath("No route found.")

    route = [end]

    while route[-1] != start:
        route.append(previous[route[-1]])

    route.reverse()

    return route, distances[end]
