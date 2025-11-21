from __future__ import annotations

from rest_framework.throttling import ScopedRateThrottle


class SpaceWriteThrottle(ScopedRateThrottle):
    scope = "space_write"


class BookingActionThrottle(ScopedRateThrottle):
    scope = "booking_action" 


class OccupancyLogThrottle(ScopedRateThrottle):
    scope = "occupancy_log"
