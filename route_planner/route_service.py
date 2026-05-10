import math
import requests
from django.conf import settings
from .fuel_data import load_fuel_stations, haversine_distance

OSRM_BASE = "http://router.project-osrm.org/route/v1/driving"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"


def geocode_location(location: str):
 
    params = {
        "q": f"{location}, USA",
        "format": "json",
        "limit": 1,
        "countrycodes": "us",
    }
    headers = {
        "User-Agent": "FuelRoutePlanner/1.0 contact@fuelroute.app"
    }
    resp = requests.get(NOMINATIM_URL, params=params, headers=headers, timeout=10)
    resp.raise_for_status()
    results = resp.json()
    if not results:
        raise ValueError(f"Could not find location: '{location}'. Please use a US city name like 'Chicago, IL'.")
    lat = float(results[0]["lat"])
    lon = float(results[0]["lon"])
    return lat, lon


def get_route(start_lat, start_lon, end_lat, end_lon):
    
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    url = f"{OSRM_BASE}/{coords}"
    params = {
        "overview": "full",
        "geometries": "geojson",
        "steps": "false",
    }
    resp = requests.get(url, params=params, timeout=20)
    resp.raise_for_status()
    data = resp.json()

    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError("Could not find a driving route between these locations.")

    route = data["routes"][0]
    geometry = route["geometry"]["coordinates"]  # [[lon, lat], ...]

    return {
        "distance_miles": route["distance"] * 0.000621371,
        "duration_seconds": route["duration"],
        "geometry": geometry,
    }


def find_stations_near_route(geometry, max_detour_miles=None):

    if max_detour_miles is None:
        max_detour_miles = settings.MAX_DETOUR_MILES

    stations = load_fuel_stations()
    total_points = len(geometry)

    # Sample every Nth point for performance
    sample_step = max(1, total_points // 300)
    sampled = geometry[::sample_step]

    nearby = []
    for station in stations:
        slat, slon = station['lat'], station['lon']
        best_dist = float('inf')
        best_idx = 0

        for idx, (rlon, rlat) in enumerate(sampled):
            d = haversine_distance(slat, slon, rlat, rlon)
            if d < best_dist:
                best_dist = d
                best_idx = idx

        if best_dist <= max_detour_miles:
            enriched = dict(station)
            enriched['detour_miles'] = round(best_dist, 2)
            enriched['route_progress'] = best_idx / max(len(sampled) - 1, 1)
            nearby.append(enriched)

    nearby.sort(key=lambda s: s['route_progress'])
    return nearby


def greedy_fuel_plan(route_distance_miles, nearby_stations, max_range=None, mpg=None):
    
    if max_range is None:
        max_range = settings.VEHICLE_MAX_RANGE_MILES
    if mpg is None:
        mpg = settings.VEHICLE_MPG

    if not nearby_stations:
        return []

    # Convert route_progress (0-1) to actual miles
    stations_with_miles = [
        (s['route_progress'] * route_distance_miles, s)
        for s in nearby_stations
        if s['route_progress'] * route_distance_miles > 1.0  # Skip stations at very start
    ]

    fuel_stops = []
    current_mile = 0.0
    tank_miles = max_range  # Start with full tank

    safety_limit = 500  # Prevent infinite loops

    while current_mile < route_distance_miles and safety_limit > 0:
        safety_limit -= 1
        reachable_end = current_mile + tank_miles

        # Can we reach the destination?
        if reachable_end >= route_distance_miles:
            break

        # Find all stations we can reach from here
        reachable = [
            (mile, s) for mile, s in stations_with_miles
            if current_mile < mile <= reachable_end
        ]

        if not reachable:
            # No stations found — route gap (shouldn't happen on US highways)
            break

        # Find the cheapest station
        cheapest_mile, cheapest_s = min(reachable, key=lambda x: x[1]['price'])

        # Look-ahead: is there something cheaper further along (still reachable)?
        better_ahead = [
            (mile, s) for mile, s in stations_with_miles
            if cheapest_mile < mile <= reachable_end
            and s['price'] < cheapest_s['price']
        ]

        if better_ahead:
            chosen_mile, chosen_s = min(better_ahead, key=lambda x: x[1]['price'])
        else:
            chosen_mile, chosen_s = cheapest_mile, cheapest_s

        # Miles driven to reach this stop
        miles_driven = chosen_mile - current_mile
        gallons_burned = miles_driven / mpg

        # Fill up completely
        tank_after_arrival = tank_miles - miles_driven
        gallons_to_fill = (max_range - tank_after_arrival) / mpg
        gallons_to_fill = round(max(0.0, gallons_to_fill), 2)

        fuel_cost = round(gallons_to_fill * chosen_s['price'], 2)

        fuel_stops.append({
            'stop_number': len(fuel_stops) + 1,
            'station_name': chosen_s['name'],
            'address': chosen_s['address'],
            'city': chosen_s['city'],
            'state': chosen_s['state'],
            'price_per_gallon': round(chosen_s['price'], 3),
            'lat': round(chosen_s['lat'], 5),
            'lon': round(chosen_s['lon'], 5),
            'mile_marker': round(chosen_mile, 1),
            'detour_miles': chosen_s['detour_miles'],
            'gallons_purchased': gallons_to_fill,
            'fuel_cost_usd': fuel_cost,
        })

        current_mile = chosen_mile
        tank_miles = max_range  # Full tank again

    return fuel_stops


def plan_route(start: str, finish: str):
    
    max_range = settings.VEHICLE_MAX_RANGE_MILES
    mpg = settings.VEHICLE_MPG

    start_lat, start_lon = geocode_location(start)
    finish_lat, finish_lon = geocode_location(finish)

    route_data = get_route(start_lat, start_lon, finish_lat, finish_lon)
    distance_miles = route_data['distance_miles']
    duration_seconds = route_data['duration_seconds']
    geometry = route_data['geometry']

    nearby_stations = find_stations_near_route(geometry)

    fuel_stops = greedy_fuel_plan(distance_miles, nearby_stations)

    total_fuel_cost = sum(s['fuel_cost_usd'] for s in fuel_stops)
    total_gallons = distance_miles / mpg

    hours = int(duration_seconds // 3600)
    minutes = int((duration_seconds % 3600) // 60)

    route_coords = [
        [round(lon, 5), round(lat, 5)]
        for lon, lat in geometry[::max(1, len(geometry) // 200)]
    ]

    return {
        "start": {
            "location": start,
            "lat": round(start_lat, 5),
            "lon": round(start_lon, 5),
        },
        "finish": {
            "location": finish,
            "lat": round(finish_lat, 5),
            "lon": round(finish_lon, 5),
        },
        "route_summary": {
            "total_distance_miles": round(distance_miles, 1),
            "estimated_duration": f"{hours}h {minutes}m",
            "vehicle_max_range_miles": max_range,
            "vehicle_mpg": mpg,
            "total_gallons_needed": round(total_gallons, 2),
            "total_fuel_cost_usd": round(total_fuel_cost, 2),
            "number_of_fuel_stops": len(fuel_stops),
        },
        "fuel_stops": fuel_stops,
        "route_geometry": {
            "type": "LineString",
            "coordinates": route_coords,
        },
        "map_url": (
            f"https://www.openstreetmap.org/directions?"
            f"engine=fossgis_osrm_car"
            f"&route={start_lat}%2C{start_lon}%3B{finish_lat}%2C{finish_lon}"
        ),
    }
