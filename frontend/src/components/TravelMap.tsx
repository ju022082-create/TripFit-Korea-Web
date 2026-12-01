
"use client";

import { useEffect } from "react";
import {
  MapContainer,
  TileLayer,
  Marker,
  Popup,
  useMap
} from "react-leaflet";

import L from "leaflet";
import "leaflet/dist/leaflet.css";

type Start = {
  name: string;
  lat: number;
  lon: number;
};

type Place = {
  contentid: string;
  title: string;
  mapx: number;
  mapy: number;
  driving_km: number;
  driving_minutes: number;
  final_score: number;
};

type Props = {
  start: Start | null;
  places: Place[];
};

function createIcon(label: string, color: string) {
  return L.divIcon({
    className: "tripfit-marker",
    html: `
      <div style="
        background:${color};
        color:white;
        width:34px;
        height:34px;
        border:3px solid white;
        border-radius:50%;
        display:flex;
        align-items:center;
        justify-content:center;
        font-weight:bold;
        box-shadow:0 2px 8px #0004;
      ">${label}</div>
    `,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -18]
  });
}

function FitBounds({ points }: {
  points: [number, number][];
}) {
  const map = useMap();

  useEffect(() => {
    if (points.length) {
      map.invalidateSize();
      map.fitBounds(L.latLngBounds(points), {
        padding: [40, 40],
        maxZoom: 13
      });
    }
  }, [map, points]);

  return null;
}

export default function TravelMap({
  start,
  places
}: Props) {

  const validPlaces = places.filter(p =>
    p.mapx != null &&
    p.mapy != null &&
    Number.isFinite(Number(p.mapx)) &&
    Number.isFinite(Number(p.mapy))
  );

  const validStart = start &&
    start.lat != null &&
    start.lon != null &&
    Number.isFinite(Number(start.lat)) &&
    Number.isFinite(Number(start.lon));

  const points: [number, number][] = validPlaces.map(
    p => [Number(p.mapy), Number(p.mapx)]
  );

  if (validStart && start) {
    points.unshift([
      Number(start.lat),
      Number(start.lon)
    ]);
  }

  const center: [number, number] =
    points[0] || [36.5, 127.8];

  return (
    <div className="space-y-4">
      <div className="isolate overflow-hidden rounded-2xl border border-slate-200">
        <MapContainer
          center={center}
          zoom={8}
          scrollWheelZoom={false}
          style={{ height: "440px", width: "100%" }}
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          <FitBounds points={points} />

          {validStart && start && (
            <Marker
              position={[
                Number(start.lat),
                Number(start.lon)
              ]}
              icon={createIcon("S", "#dc2626")}
            >
              <Popup>
                <strong>출발지</strong>
                <br />
                {start.name}
              </Popup>
            </Marker>
          )}

          {validPlaces.map(place => {
            const rank = places.indexOf(place) + 1;

            return (
              <Marker
                key={place.contentid}
                position={[
                  Number(place.mapy),
                  Number(place.mapx)
                ]}
                icon={createIcon(
                  String(rank),
                  "#047857"
                )}
              >
                <Popup>
                  <strong>
                    {rank}. {place.title}
                  </strong>
                  <br />
                  자동차 거리: {place.driving_km.toFixed(1)}km
                  <br />
                  예상 시간: {Math.round(place.driving_minutes)}분
                  <br />
                  추천 점수: {place.final_score.toFixed(1)}점
                  <br />
                  <a
                    href={`https://map.kakao.com/link/map/${encodeURIComponent(place.title)},${place.mapy},${place.mapx}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    카카오맵에서 보기
                  </a>
                </Popup>
              </Marker>
            );
          })}
        </MapContainer>
      </div>

      <div className="flex flex-wrap gap-5 text-sm text-slate-600">
        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full bg-red-600" />
          출발지
        </span>
        <span className="flex items-center gap-2">
          <span className="h-3 w-3 rounded-full bg-emerald-700" />
          추천 여행지
        </span>
      </div>
    </div>
  );
}
