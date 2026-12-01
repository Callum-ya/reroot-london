from routing_service import load_network, calculate_routes

graph = load_network()

start = (51.4812563, -0.0300462)
end = (51.4667585, -0.040992)

results = calculate_routes(graph, start, end)

for name, details in results.items():

    print(f"\n{name.upper()}")
    print(f"Distance: {details['distance']:.0f} m")
    print(f"Walking time: {details['time']:.1f} min")
    print(f"Canopy: {details['canopy']:.1%}")
    print(f"Mean NO2: {details['no2']:.2f}")
    print(f"Exposure: {details['exposure']:.2f}")
    print(f"Geometry segments: {len(details['lines'])}")