"""Bluye real navigation engine (Phase 4B — ADDITIVE).

This package turns a spoken destination into a real, drawable route:

    geocoder.py        "Charminar"                -> {lat, lon, display_name}  (Nominatim)
    route_engine.py    current GPS + destination  -> polyline/steps/distance   (OpenRouteService)
    navigation_state.py the active route + live progress derived from phone GPS
    route_manager.py    orchestrates the above and is the process-wide singleton

Scope is deliberately narrow (see Phase 4B spec): destination search, one route
calculation (driving-car), storage, and a REST snapshot for the dashboard. There
is NO rerouting, NO arrival detection, NO spoken navigation (TTS), NO traffic and
NO alternative routes here. The frozen voice engine and the mock
``bluye.navigation`` simulator are untouched.

The OpenRouteService key lives ONLY in the backend .env
(OPENROUTESERVICE_API_KEY) and is never sent to the frontend or the phone.
"""
from __future__ import annotations

from navigation.navigation_state import (
    Geocoded,
    NavigationState,
    Route,
    RouteStep,
    navigation_state,
)
from navigation.route_manager import RouteManager, route_manager

__all__ = [
    "Geocoded",
    "Route",
    "RouteStep",
    "NavigationState",
    "navigation_state",
    "RouteManager",
    "route_manager",
]
