import faulthandler
import logging
from contextlib import nullcontext

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .serializers import TripPlanSerializer
from .services.geocoding import search_places
from .services.http import UpstreamError
from .services.planner import TripRequest, plan_trip
from .services.weather import WeatherNeeded, client_weather, series_from_client

logger = logging.getLogger(__name__)


class PlanThrottle(AnonRateThrottle):
    scope = "plan"


def _upstream_failure(exc: UpstreamError) -> Response:
    logger.warning("upstream failure: %s", exc)
    return Response(
        {"detail": f"The {exc.service} service is unavailable right now: {exc.message}"},
        status=status.HTTP_502_BAD_GATEWAY,
    )


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 3:
        return Response({"results": []})
    try:
        return Response({"results": search_places(query)})
    except UpstreamError as exc:
        return _upstream_failure(exc)


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request):
    serializer = TripPlanSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    trip = TripRequest(
        origin=(data["origin"]["lat"], data["origin"]["lon"]),
        destination=(data["destination"]["lat"], data["destination"]["lon"]),
        departure=data["departure"],
        load_lb=data["load_lb"],
        interval_miles=int(data["interval_miles"]),
    )
    supplied = data.get("weather")
    if supplied:
        series = {
            (pt["lat"], pt["lon"]): series_from_client(supplied["first_date"], pt)
            for pt in supplied["points"]
        }
        context = client_weather(supplied["first_date"], supplied["last_date"], series)
    else:
        context = nullcontext()
    # If a plan ever hangs, dump every thread's stack to the logs to show where.
    faulthandler.dump_traceback_later(40, exit=False)
    try:
        with context:
            return Response(plan_trip(trip))
    except WeatherNeeded as exc:
        # Tell the browser which forecasts to fetch itself (see WeatherNeeded).
        return Response(
            {
                "code": "weather_needed",
                "detail": "Fetch these forecasts from Open-Meteo and send them back.",
                "weather_request": {
                    "first_date": exc.first.isoformat(),
                    "last_date": exc.last.isoformat(),
                    "points": [[lat, lon] for lat, lon in exc.points],
                },
            },
            status=status.HTTP_409_CONFLICT,
        )
    except UpstreamError as exc:
        return _upstream_failure(exc)
    finally:
        faulthandler.cancel_dump_traceback_later()
