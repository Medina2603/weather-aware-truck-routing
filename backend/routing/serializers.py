from datetime import UTC, datetime, timedelta

from rest_framework import serializers

from .domain.checkpoints import ALLOWED_INTERVALS_MILES

MAX_DEPARTURE_LEAD = timedelta(days=7)
DEPARTURE_GRACE = timedelta(hours=1)


class PointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=200)


MAX_CLIENT_POINTS = 1000
MAX_CLIENT_HOURS = 24 * 17
SERIES_FIELDS = ("wind_mph", "gust_mph", "rain_in", "snow_in")


class SeriesField(serializers.ListField):
    child = serializers.FloatField(min_value=0, max_value=500)
    max_length = MAX_CLIENT_HOURS


class ClientPointSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    wind_mph = SeriesField()
    gust_mph = SeriesField()
    rain_in = SeriesField()
    snow_in = SeriesField()


class ClientWeatherSerializer(serializers.Serializer):
    """Hourly forecasts the browser fetched from Open-Meteo, starting at 00:00 UTC of first_date."""

    first_date = serializers.DateField()
    last_date = serializers.DateField()
    points = ClientPointSerializer(many=True, max_length=MAX_CLIENT_POINTS)

    def validate(self, attrs):
        hours = ((attrs["last_date"] - attrs["first_date"]).days + 1) * 24
        if hours <= 0 or hours > MAX_CLIENT_HOURS:
            raise serializers.ValidationError("Invalid forecast window.")
        for point in attrs["points"]:
            if any(len(point[f]) != hours for f in SERIES_FIELDS):
                raise serializers.ValidationError(f"Each series must have {hours} hourly values.")
        return attrs


class TripPlanSerializer(serializers.Serializer):
    origin = PointSerializer()
    destination = PointSerializer()
    departure = serializers.DateTimeField(
        help_text="ISO 8601; a value without an offset is read as UTC"
    )
    load_lb = serializers.FloatField(min_value=0, max_value=80_000)
    interval_miles = serializers.ChoiceField(choices=ALLOWED_INTERVALS_MILES, default=25)
    weather = ClientWeatherSerializer(required=False)

    def validate_departure(self, value: datetime) -> datetime:
        now = datetime.now(UTC)
        if value < now - DEPARTURE_GRACE:
            raise serializers.ValidationError("Departure cannot be in the past.")
        if value > now + MAX_DEPARTURE_LEAD:
            raise serializers.ValidationError(
                "Departure must be within the next 7 days (forecast range)."
            )
        return value.astimezone(UTC)

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if abs(o["lat"] - d["lat"]) < 1e-4 and abs(o["lon"] - d["lon"]) < 1e-4:
            raise serializers.ValidationError("Origin and destination must be different places.")
        return attrs
