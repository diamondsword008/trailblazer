import base64
import json
import math
import urllib.error
import urllib.parse
import urllib.request

TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
GEOCODE_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "Trailblazer-student-project/1.0"
ATTRIBUTION = "© OpenStreetMap contributors"

TILE_SIZE = 256
MAX_LAT = 85.0511
MIN_ZOOM = 3
MAX_ZOOM = 18

DEFAULT_CENTER = (41.5868, -93.6250)
DEFAULT_ZOOM = 11


class MapError(Exception):
    pass


class GeocodeError(Exception):
    pass


def _get(url, opener, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    return opener(request, timeout=timeout)


def clamp_lat(lat):
    return max(-MAX_LAT, min(MAX_LAT, lat))


def latlon_to_world(lat, lon, zoom):
    lat = clamp_lat(lat)
    world = TILE_SIZE * (2 ** zoom)
    x = (lon + 180.0) / 360.0 * world
    siny = math.sin(math.radians(lat))
    y = (0.5 - math.log((1 + siny) / (1 - siny)) / (4 * math.pi)) * world
    return x, y


def world_to_latlon(x, y, zoom):
    world = TILE_SIZE * (2 ** zoom)
    lon = x / world * 360.0 - 180.0
    n = math.pi - 2 * math.pi * y / world
    lat = math.degrees(math.atan(math.sinh(n)))
    return lat, lon


def latlon_to_view(lat, lon, center_lat, center_lon, zoom, width, height):
    x, y = latlon_to_world(lat, lon, zoom)
    cx, cy = latlon_to_world(center_lat, center_lon, zoom)
    return x - cx + width / 2.0, y - cy + height / 2.0


def pan_center(center_lat, center_lon, zoom, dx_px, dy_px):
    cx, cy = latlon_to_world(center_lat, center_lon, zoom)
    lat, lon = world_to_latlon(cx + dx_px, cy + dy_px, zoom)
    return clamp_lat(lat), lon


def fit_view(points, width, height, pad=45, max_zoom=15, min_zoom=MIN_ZOOM):
    points = [(float(a), float(b)) for a, b in points]
    if not points:
        return DEFAULT_CENTER[0], DEFAULT_CENTER[1], DEFAULT_ZOOM
    if len(set(points)) == 1:
        return points[0][0], points[0][1], max_zoom

    for zoom in range(max_zoom, min_zoom - 1, -1):
        coords = [latlon_to_world(lat, lon, zoom) for lat, lon in points]
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        if max(xs) - min(xs) <= width - 2 * pad and max(ys) - min(ys) <= height - 2 * pad:
            lat, lon = world_to_latlon((max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0, zoom)
            return lat, lon, zoom

    lat = sum(p[0] for p in points) / len(points)
    lon = sum(p[1] for p in points) / len(points)
    return lat, lon, min_zoom


def tiles_for_view(center_lat, center_lon, zoom, width, height):
    cx, cy = latlon_to_world(center_lat, center_lon, zoom)
    left, top = cx - width / 2.0, cy - height / 2.0
    count = 2 ** zoom
    tiles = []
    for ty in range(int(math.floor(top / TILE_SIZE)), int(math.floor((top + height) / TILE_SIZE)) + 1):
        if ty < 0 or ty >= count:
            continue
        for tx in range(int(math.floor(left / TILE_SIZE)), int(math.floor((left + width) / TILE_SIZE)) + 1):
            tiles.append((zoom, tx % count, ty, tx * TILE_SIZE - left, ty * TILE_SIZE - top))
    return tiles


def fetch_tile(z, x, y, opener=urllib.request.urlopen, timeout=8):
    url = TILE_URL.format(z=z, x=x, y=y)
    try:
        with _get(url, opener, timeout) as response:
            data = response.read()
    except urllib.error.HTTPError as err:
        raise MapError("The map server returned an error (HTTP %d)." % err.code) from None
    except urllib.error.URLError:
        raise MapError("Couldn't reach the map server. Check your internet connection.") from None
    except (TimeoutError, OSError):
        raise MapError("The map server took too long to answer.") from None
    if not data:
        raise MapError("The map server didn't return a picture.")
    return data


def png_to_base64(png_bytes):
    return base64.b64encode(png_bytes).decode("ascii")


def geocode_address(address, opener=urllib.request.urlopen, timeout=8):
    address = (address or "").strip()
    if not address:
        raise GeocodeError("Type an address first.")
    params = {"q": address, "format": "json", "limit": 1, "countrycodes": "us"}
    url = GEOCODE_URL + "?" + urllib.parse.urlencode(params)
    try:
        with _get(url, opener, timeout) as response:
            results = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raise GeocodeError("Address lookup returned an error (HTTP %d)." % err.code) from None
    except urllib.error.URLError:
        raise GeocodeError("Couldn't reach the address lookup. Check your internet connection.") from None
    except (TimeoutError, OSError, ValueError):
        raise GeocodeError("Address lookup gave an unreadable answer.") from None
    if not results:
        raise GeocodeError("Couldn't find that address.")
    top = results[0]
    return float(top["lat"]), float(top["lon"]), top.get("display_name", address)


def maps_search_url(lat, lon):
    return "https://www.google.com/maps/search/?" + urllib.parse.urlencode(
        {"api": 1, "query": f"{float(lat):.6f},{float(lon):.6f}"})


def maps_directions_url(lat, lon):
    return "https://www.google.com/maps/dir/?" + urllib.parse.urlencode(
        {"api": 1, "destination": f"{float(lat):.6f},{float(lon):.6f}"})
