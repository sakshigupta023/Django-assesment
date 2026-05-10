# Fuel Route Planner API

A Django REST API that plans optimal fuel stops for a road trip across the USA.

## Features
- Input: Start and finish city (both within USA)
- Output: Optimal fuel stops based on cheapest prices along the route
- Vehicle: 500 mile max range, 10 MPG
- Returns total fuel cost and route map link

## Tech Stack
- **Django 5** + Django REST Framework
- **OSRM** (free, no API key) — routing
- **Nominatim/OpenStreetMap** (free, no API key) — geocoding
- **Local CSV** — fuel price data (6,600+ stations)

## Setup Instructions

### 1. Clone / unzip the project

```bash
cd fuel_route_project
```

### 2. Create virtual environment

```bash
python3 -m venv venv
source venv/bin/activate        # Linux/Mac
# OR
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Run migrations (minimal — no models used)

```bash
python manage.py migrate
```

### 5. Start the server

```bash
python manage.py runserver
```

Server runs at: `http://127.0.0.1:8000`

---

## API Usage

### Endpoint

```
POST /api/route/
Content-Type: application/json
```

### Request Body

```json
{
  "start": "New York, NY",
  "finish": "Los Angeles, CA"
}
```

### Example using curl

```bash
curl -X POST http://127.0.0.1:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start": "New York, NY", "finish": "Los Angeles, CA"}'
```

### Example Response

```json
{
  "start": {
    "location": "New York, NY",
    "lat": 40.7128,
    "lon": -74.006
  },
  "finish": {
    "location": "Los Angeles, CA",
    "lat": 34.0522,
    "lon": -118.2437
  },
  "route_summary": {
    "total_distance_miles": 2789.5,
    "estimated_duration": "40h 12m",
    "vehicle_max_range_miles": 500,
    "vehicle_mpg": 10,
    "total_gallons_needed": 278.95,
    "total_fuel_cost_usd": 872.30,
    "number_of_fuel_stops": 6
  },
  "fuel_stops": [
    {
      "stop_number": 1,
      "station_name": "PILOT TRAVEL CENTER #45",
      "address": "I-76, EXIT 286",
      "city": "Somerset",
      "state": "PA",
      "price_per_gallon": 2.899,
      "lat": 40.0,
      "lon": -79.0,
      "mile_marker": 310.2,
      "detour_miles": 0.5,
      "gallons_purchased": 48.5,
      "fuel_cost_usd": 140.60
    }
  ],
  "route_geometry": {
    "type": "LineString",
    "coordinates": [[-74.006, 40.7128], ...]
  },
  "map_url": "https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=40.7128%2C-74.006%3B34.0522%2C-118.2437"
}
```

---

## Testing with Postman

1. Open Postman
2. Create new **POST** request
3. URL: `http://127.0.0.1:8000/api/route/`
4. Go to **Body** → select **raw** → select **JSON**
5. Paste:
```json
{
  "start": "Chicago, IL",
  "finish": "Dallas, TX"
}
```
6. Click **Send**

### Good test routes to demonstrate:
- Chicago, IL → Dallas, TX (~920 miles, 2 fuel stops)
- New York, NY → Los Angeles, CA (~2800 miles, 6 fuel stops)
- Seattle, WA → Miami, FL (~3300 miles, 7 fuel stops)

---

## Architecture Overview

```
POST /api/route/
       │
       ▼
  views.py (RoutePlannerView)
       │
       ▼
  route_service.py
    ├── geocode_location()     → Nominatim API (2 calls)
    ├── get_route()            → OSRM API (1 call) ✓ IDEAL
    ├── find_stations_near_route()  → Local CSV only
    └── greedy_fuel_plan()     → Pure Python algorithm
       │
       ▼
  fuel_data.py
    └── load_fuel_stations()   → Reads CSV, cached in memory
```

## Algorithm: Greedy Look-Ahead Fuel Optimizer

1. Start at position 0 with full tank (500 miles range)
2. Find all stations reachable within current range
3. Pick the cheapest reachable station
4. Check if something even cheaper is accessible further ahead — if yes, go there
5. Fill up completely at chosen station
6. Repeat until destination is reachable
