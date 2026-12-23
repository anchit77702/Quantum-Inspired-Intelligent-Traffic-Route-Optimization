"""Core smoke checks for the recovered CITYSWARM preview."""
from main import CityModel, RoutingEngine, ConstraintDrivenTraffic, TrafficApp, Car

class Var:
    def __init__(self, value=None):
        self.value = value
    def get(self):
        return self.value
    def set(self, value):
        self.value = value

def main():
    a = TrafficApp.__new__(TrafficApp)
    a.city = CityModel()
    a.router = RoutingEngine(a.city)
    a.generator = ConstraintDrivenTraffic(a.city)
    a.day_var = Var("Monday")
    a.home_lookup = {h.id: h for h in a.city.homes}
    a.world_seconds = 7 * 3600 + 50 * 60
    a.weather = "Clear"
    a.last_demand_refresh = -999999
    a.traffic_counts = {}
    a.predicted_counts = {}
    a.generated_trips = 0
    a.test_car = None
    a.test_running = False
    a.xy = lambda x, y: (x, y)
    a._initialize_fleet()
    assert len(a.cars) == 120 and len(a.city.signals) == 6
    for start in a.city.nodes:
        for goal in a.city.nodes:
            for opt in (False, True):
                path = a.router.shortest_path(start, goal, {}, a.world_seconds, opt)
                assert path[0] == start and path[-1] == goal
                assert all(any(v == y for v, _ in a.city.neighbors(x)) for x, y in zip(path, path[1:]))
    a._load_map()
    assert a.map_image.size == (2048, 1365) or a.map_image.width > 0
    a._refresh_demand(True)
    assert a.generated_trips > 0 and any(c.active for c in a.cars)
    a.test_mode = "normal"
    a.test_status = Var()
    start, goal = "LNW", "NW"
    route = a.router.shortest_path(start, goal, {}, a.world_seconds, False)
    a.test_car = Car(999999, "__TEST__", start, goal, route, "normal", active=True, source="test", parked_at="moving")
    a.test_running = True
    a.cars.append(a.test_car)
    assert len(a.car_xy(a.test_car)) == 2
    for _ in range(100):
        a.world_seconds += 1
        a._update_cars(1)
        if not a.test_running:
            break
    assert not a.test_running and a.last_test_result["path"] == route
    assert a.last_test_result["distance_m"] > 0
    a.last_demand_refresh = 86340
    a.world_seconds = 0
    a._refresh_demand()
    assert a.last_demand_refresh == 0
    print("CITYSWARM core smoke checks passed.")

if __name__ == "__main__":
    main()
