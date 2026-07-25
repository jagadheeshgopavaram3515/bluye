"use client";

import "leaflet/dist/leaflet.css";

import { useEffect, useRef } from "react";
import {
  CircleMarker,
  MapContainer,
  Polyline,
  TileLayer,
  useMap,
} from "react-leaflet";

const FALLBACK_CENTER: [number, number] = [17.385, 78.4867];

function FitMiniRoute({
  routeKey,
  polyline,
  current,
  destination,
}: {
  routeKey: string;
  polyline: [number, number][];
  current: [number, number] | null;
  destination: [number, number] | null;
}) {
  const map = useMap();
  const lastKey = useRef("");

  useEffect(() => {
    if (routeKey === lastKey.current) return;
    lastKey.current = routeKey;
    const points = [...polyline];
    if (current) points.push(current);
    if (destination) points.push(destination);
    if (points.length >= 2) {
      map.fitBounds(points, { padding: [18, 18], animate: false });
    } else if (points.length === 1) {
      map.setView(points[0], 15, { animate: false });
    }
  }, [current, destination, map, polyline, routeKey]);

  return null;
}

export default function MiniRouteMap({
  polyline,
  current,
  destination,
}: {
  polyline: [number, number][];
  current: [number, number] | null;
  destination: [number, number] | null;
}) {
  const routeKey = `${destination?.join(",") ?? "none"}:${polyline.length}`;

  return (
    <MapContainer
      center={current ?? destination ?? FALLBACK_CENTER}
      zoom={13}
      className="h-full w-full"
      attributionControl={false}
      zoomControl={false}
      dragging={false}
      scrollWheelZoom={false}
      doubleClickZoom={false}
      keyboard={false}
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution=""
      />
      {polyline.length > 1 && (
        <Polyline
          key={`mini-line-${routeKey}`}
          positions={polyline}
          pathOptions={{
            color: "#3bc9ff",
            weight: 5,
            opacity: 0.95,
            lineJoin: "round",
            lineCap: "round",
          }}
        />
      )}
      {destination && (
        <CircleMarker
          key={`mini-dest-${routeKey}`}
          center={destination}
          radius={7}
          pathOptions={{
            color: "#ffffff",
            weight: 2,
            fillColor: "#ff4d6d",
            fillOpacity: 1,
          }}
        />
      )}
      {current && (
        <CircleMarker
          center={current}
          radius={7}
          pathOptions={{
            color: "#ffffff",
            weight: 2,
            fillColor: "#3bc9ff",
            fillOpacity: 1,
          }}
        />
      )}
      <FitMiniRoute
        routeKey={routeKey}
        polyline={polyline}
        current={current}
        destination={destination}
      />
    </MapContainer>
  );
}
