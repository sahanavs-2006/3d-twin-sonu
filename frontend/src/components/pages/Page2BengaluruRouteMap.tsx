import React, { useEffect, useRef, useState } from 'react';
import {
  Search,
  ArrowUpDown,
  MapPin,
  Navigation,
  Box,
  Crosshair,
  Loader2,
  Droplet,
  Zap,
  Flame,
  Activity
} from 'lucide-react';
import { UtilityRecord } from '../../types/infrastructure';

declare global {
  interface Window {
    L: any;
  }
}

export interface PlacePoint {
  name: string;
  lat: number;
  lon: number;
}

export interface RouteResultData {
  route_length_m: number;
  total_pipes_found: number;
  counts: { water: number; drainage: number; electrical: number; gas: number };
  utilities_3d: UtilityRecord[];
  label: string;
  routeCoords: Array<[number, number]>;
  geojson?: any;
  window_center?: { lat: number; lon: number; s_m: number } | null;
}

export interface RouteMapState {
  fromQuery: string;
  toQuery: string;
  fromPlace: PlacePoint | null;
  toPlace: PlacePoint | null;
  routeResult: RouteResultData | null;
}

export const DEFAULT_ROUTE_MAP_STATE: RouteMapState = {
  fromQuery: 'RV College of Engineering (RVCE), Mysore Road',
  toQuery: 'Majestic / Kempegowda Bus Station',
  fromPlace: {
    name: 'RV College of Engineering (RVCE)',
    lat: 12.9238,
    lon: 77.4988
  },
  toPlace: {
    name: 'Majestic / Kempegowda Bus Station',
    lat: 12.9767,
    lon: 77.5713
  },
  routeResult: null
};

interface Page2BengaluruRouteMapProps {
  routeState: RouteMapState;
  onUpdateRouteState: React.Dispatch<React.SetStateAction<RouteMapState>>;
  onLoadRouteIn3D: (utilities: UtilityRecord[], routeLabel: string) => void;
}

const BLR_BOUNDS: [[number, number], [number, number]] = [
  [12.70, 77.30],
  [13.30, 77.90]
];

const UTIL_COLORS: Record<string, string> = {
  water: '#0284c7',
  sewer: '#10b981',
  sewer_trunk: '#8b5cf6',
  electric: '#ef4444',
  gas: '#f59e0b'
};

export const Page2BengaluruRouteMap: React.FC<Page2BengaluruRouteMapProps> = ({
  routeState,
  onUpdateRouteState,
  onLoadRouteIn3D,
}) => {
  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<any>(null);
  const viewportLayerRef = useRef<any>(null);
  const routeLayerRef = useRef<any>(null);
  const routePipesLayerRef = useRef<any>(null);
  const markersLayerRef = useRef<any>(null);
  const pickModeRef = useRef<'from' | 'to' | null>(null);

  const { fromQuery, toQuery, fromPlace, toPlace, routeResult } = routeState;
  const setFromQuery = (q: string) => onUpdateRouteState(prev => ({ ...prev, fromQuery: q }));
  const setToQuery = (q: string) => onUpdateRouteState(prev => ({ ...prev, toQuery: q }));
  const setFromPlace = (p: PlacePoint | null) => onUpdateRouteState(prev => ({ ...prev, fromPlace: p }));
  const setToPlace = (p: PlacePoint | null) => onUpdateRouteState(prev => ({ ...prev, toPlace: p }));
  const setRouteResult = (r: RouteResultData | null) => onUpdateRouteState(prev => ({ ...prev, routeResult: r }));

  const [fromSuggestions, setFromSuggestions] = useState<PlacePoint[]>([]);
  const [toSuggestions, setToSuggestions] = useState<PlacePoint[]>([]);
  const [pickMode, setPickMode] = useState<'from' | 'to' | null>('from');

  const [loading, setLoading] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    pickModeRef.current = pickMode;
  }, [pickMode]);

  // Initialize Leaflet 1.9.4 Map bounded strictly to Bengaluru
  useEffect(() => {
    const container = mapContainerRef.current;
    if (!container || !window.L || mapInstanceRef.current) return;

    const L = window.L;
    const map = L.map(container, {
      preferCanvas: true,
      zoomControl: false,
      maxBounds: BLR_BOUNDS,
      maxBoundsViscosity: 1.0,
      minZoom: 11,
      maxZoom: 19
    }).setView([12.955, 77.56], 13);

    L.control.zoom({ position: 'topright' }).addTo(map);

    const osmLayer = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors'
    });

    const cartoFallbackLayer = L.tileLayer('https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png', {
      maxZoom: 19,
      subdomains: 'abcd',
      attribution: '&copy; OpenStreetMap &copy; CARTO'
    });

    let switchedToFallback = false;
    let osmErrors = 0;
    osmLayer.on('tileerror', () => {
      osmErrors += 1;
      if (!switchedToFallback && osmErrors >= 3) {
        switchedToFallback = true;
        if (map.hasLayer(osmLayer)) map.removeLayer(osmLayer);
        cartoFallbackLayer.addTo(map);
      }
    });

    osmLayer.addTo(map);
    setTimeout(() => map.invalidateSize(), 250);

    viewportLayerRef.current = L.layerGroup().addTo(map);
    routePipesLayerRef.current = L.layerGroup().addTo(map);
    routeLayerRef.current = L.layerGroup().addTo(map);
    markersLayerRef.current = L.layerGroup().addTo(map);

    const resolvePlaceLabel = async (lat: number, lon: number, target: 'from' | 'to') => {
      const tempLabel = `Locating (${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E)`;
      setRouteResult(null);
      if (target === 'from') {
        setFromPlace({ name: tempLabel, lat, lon });
        setFromQuery(tempLabel);
        setFromSuggestions([]);
      } else {
        setToPlace({ name: tempLabel, lat, lon });
        setToQuery(tempLabel);
        setToSuggestions([]);
      }
      try {
        const res = await fetch(
          `/api/blr/reverse-geocode?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`
        );
        if (!res.ok) return;
        const data = await res.json();
        const resolvedName = data.name || tempLabel;
        if (target === 'from') {
          setFromPlace({ name: resolvedName, lat, lon });
          setFromQuery(resolvedName);
        } else {
          setToPlace({ name: resolvedName, lat, lon });
          setToQuery(resolvedName);
        }
      } catch {
        // keep coordinate fallback
      }
    };

    // Click anywhere in Bengaluru with cursor/arrow to set From -> To
    map.on('click', (e: any) => {
      const mode = pickModeRef.current;
      if (!mode) return;
      const { lat, lng } = e.latlng;
      if (mode === 'from') {
        resolvePlaceLabel(lat, lng, 'from');
        setPickMode('to');
      } else {
        resolvePlaceLabel(lat, lng, 'to');
        setPickMode('from');
      }
    });

    // Stream background Bengaluru pipes when zoomed in >= 15
    let debounce: any = null;
    map.on('moveend', () => {
      clearTimeout(debounce);
      debounce = setTimeout(async () => {
        if (!viewportLayerRef.current) return;
        if (map.getZoom() < 15) {
          viewportLayerRef.current.clearLayers();
          return;
        }
        const b = map.getBounds();
        const bbox = `${b.getWest()},${b.getSouth()},${b.getEast()},${b.getNorth()}`;
        try {
          const res = await fetch(`/api/blr/assets?bbox=${bbox}`);
          if (!res.ok) return;
          const data = await res.json();
          viewportLayerRef.current.clearLayers();
          (data.features || []).forEach((f: any) => {
            const coords = f.geometry.coordinates.map((c: [number, number]) => [c[1], c[0]]);
            const col = UTIL_COLORS[f.properties.utility] || '#64748b';
            L.polyline(coords, {
              color: col,
              weight: 2,
              opacity: 0.45
            }).addTo(viewportLayerRef.current);
          });
        } catch {
          // ignore transient viewport errors
        }
      }, 220);
    });

    mapInstanceRef.current = map;

    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  // Update draggable A / B pin markers & selection circle whenever From / To changes
  useEffect(() => {
    const L = window.L;
    const group = markersLayerRef.current;
    if (!L || !group) return;
    group.clearLayers();

    const resolveDraggedLabel = async (lat: number, lon: number, target: 'from' | 'to') => {
      const tempLabel = `Locating (${lat.toFixed(4)}°N, ${lon.toFixed(4)}°E)`;
      setRouteResult(null);
      if (target === 'from') {
        setFromPlace({ name: tempLabel, lat, lon });
        setFromQuery(tempLabel);
      } else {
        setToPlace({ name: tempLabel, lat, lon });
        setToQuery(tempLabel);
      }
      try {
        const res = await fetch(
          `/api/blr/reverse-geocode?lat=${encodeURIComponent(lat)}&lon=${encodeURIComponent(lon)}`
        );
        if (!res.ok) return;
        const data = await res.json();
        const resolvedName = data.name || tempLabel;
        if (target === 'from') {
          setFromPlace({ name: resolvedName, lat, lon });
          setFromQuery(resolvedName);
        } else {
          setToPlace({ name: resolvedName, lat, lon });
          setToQuery(resolvedName);
        }
      } catch {
        // keep coordinate fallback
      }
    };

    const makePin = (letter: string, bgColor: string) =>
      L.divIcon({
        className: 'blr-route-pin',
        html: `<div style="width:26px;height:26px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:${bgColor};border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);display:flex;align-items:center;justify-content:center;"><span style="transform:rotate(45deg);color:#fff;font-weight:700;font-size:12px;font-family:sans-serif;">${letter}</span></div>`,
        iconSize: [26, 26],
        iconAnchor: [13, 26]
      });

    if (fromPlace) {
      const mFrom = L.marker([fromPlace.lat, fromPlace.lon], {
        draggable: true,
        icon: makePin('A', '#16a34a')
      })
        .bindTooltip(`From (drag to move): ${fromPlace.name}`, { permanent: false })
        .addTo(group);
      mFrom.on('dragend', (ev: any) => {
        const pos = ev.target.getLatLng();
        resolveDraggedLabel(pos.lat, pos.lng, 'from');
      });
    }

    if (toPlace) {
      const mTo = L.marker([toPlace.lat, toPlace.lon], {
        draggable: true,
        icon: makePin('B', '#dc2626')
      })
        .bindTooltip(`To (drag to move): ${toPlace.name}`, { permanent: false })
        .addTo(group);
      mTo.on('dragend', (ev: any) => {
        const pos = ev.target.getLatLng();
        resolveDraggedLabel(pos.lat, pos.lng, 'to');
      });
    }

    // Always draw focus circle centered on selected A & B positions
    if (fromPlace && toPlace) {
      const midLat = (fromPlace.lat + toPlace.lat) / 2;
      const midLon = (fromPlace.lon + toPlace.lon) / 2;
      const dLatM = (toPlace.lat - fromPlace.lat) * 111320;
      const dLonM = (toPlace.lon - fromPlace.lon) * 111320 * Math.cos((midLat * Math.PI) / 180);
      const halfSpanM = Math.sqrt(dLatM * dLatM + dLonM * dLonM) / 2;
      L.circle([midLat, midLon], {
        radius: Math.max(45, Math.min(800, halfSpanM + 20)),
        color: '#d97706',
        weight: 2.5,
        fillColor: '#fbbf24',
        fillOpacity: 0.22
      })
        .bindTooltip('Selected A–B Focus Area', { permanent: false })
        .addTo(group);
    }
  }, [fromPlace, toPlace]);

  // Autocomplete search for Bengaluru places
  const searchPlaces = async (q: string, target: 'from' | 'to') => {
    if (target === 'from') setFromQuery(q);
    else setToQuery(q);

    if (q.trim().length < 2) {
      if (target === 'from') setFromSuggestions([]);
      else setToSuggestions([]);
      return;
    }

    try {
      const res = await fetch(`/api/blr/geocode?q=${encodeURIComponent(q.trim())}`);
      if (!res.ok) return;
      const data = await res.json();
      if (target === 'from') setFromSuggestions(data.results || []);
      else setToSuggestions(data.results || []);
    } catch {
      // ignore
    }
  };

  const handleSwap = () => {
    const tempP = fromPlace;
    const tempQ = fromQuery;
    setFromPlace(toPlace);
    setFromQuery(toQuery);
    setToPlace(tempP);
    setToQuery(tempQ);
  };

  const handleFindRouteAndPipelines = async () => {
    if (!fromPlace || !toPlace) {
      setErrorMsg('Please select both From and To locations in Bengaluru.');
      return;
    }
    setErrorMsg(null);
    setLoading(true);

    try {
      // 1. Fetch road driving route via OSRM (fallback to straight-line corridor if offline)
      let routeCoords: Array<[number, number]> = [
        [fromPlace.lon, fromPlace.lat],
        [toPlace.lon, toPlace.lat]
      ];
      try {
        const osrmUrl = `https://router.project-osrm.org/route/v1/driving/${fromPlace.lon},${fromPlace.lat};${toPlace.lon},${toPlace.lat}?overview=full&geometries=geojson`;
        const osrmRes = await fetch(osrmUrl);
        if (osrmRes.ok) {
          const osrmData = await osrmRes.json();
          const coords = osrmData?.routes?.[0]?.geometry?.coordinates;
          if (Array.isArray(coords) && coords.length >= 2) {
            routeCoords = coords;
          }
        }
      } catch {
        // Offline fallback uses direct [From, To] corridor
      }

      // 2. Query real Bengaluru underground pipelines along this route
      const res = await fetch('/api/blr/route-utilities', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          route: routeCoords,
          corridor_half_width_m: 45,
          from_label: fromPlace.name,
          to_label: toPlace.name
        })
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: 'Route query failed.' }));
        throw new Error(err.detail || 'Route query failed.');
      }

      const data = await res.json();
      const winKm = data.window_center ? ` • 3D Window @ ${(data.window_center.s_m / 1000).toFixed(2)} km` : '';
      setRouteResult({
        route_length_m: data.route_length_m,
        total_pipes_found: data.total_pipes_found,
        counts: data.counts,
        utilities_3d: data.utilities_3d,
        label: `${fromPlace.name} → ${toPlace.name}${winKm}`,
        routeCoords,
        geojson: data.geojson,
        window_center: data.window_center
      });
    } catch (e: any) {
      setErrorMsg(e.message || 'Failed to compute route.');
    } finally {
      setLoading(false);
    }
  };

  // Draw or restore Route & Underground Pipelines whenever routeResult changes or page remounts
  useEffect(() => {
    const L = window.L;
    const map = mapInstanceRef.current;
    if (!L || !map || !routeLayerRef.current || !routePipesLayerRef.current) return;

    routeLayerRef.current.clearLayers();
    routePipesLayerRef.current.clearLayers();
    if (!routeResult || !routeResult.routeCoords || routeResult.routeCoords.length < 2) return;

    const { routeCoords, geojson } = routeResult;
    const latLngs = routeCoords.map((c) => [c[1], c[0]]);
    L.polyline(latLngs, { color: '#1e3a8a', weight: 7, opacity: 0.7 }).addTo(routeLayerRef.current);
    const mainLine = L.polyline(latLngs, { color: '#3b82f6', weight: 4.5, opacity: 0.95 }).addTo(routeLayerRef.current);

    const step = Math.max(1, Math.floor(routeCoords.length / 8));
    for (let idx = step; idx < routeCoords.length - 1; idx += step) {
      const [lon1, lat1] = routeCoords[idx - 1];
      const [lon2, lat2] = routeCoords[idx];
      const angleDeg = (Math.atan2(lon2 - lon1, lat2 - lat1) * 180) / Math.PI - 90;
      L.marker([lat2, lon2], {
        interactive: false,
        icon: L.divIcon({
          className: 'route-dir-arrow',
          html: `<div style="transform:rotate(${angleDeg.toFixed(1)}deg);color:#ffffff;text-shadow:0 0 3px #1e3a8a;font-size:13px;font-weight:900;line-height:1;">➤</div>`,
          iconSize: [16, 16],
          iconAnchor: [8, 8]
        })
      }).addTo(routeLayerRef.current);
    }

    (geojson?.features || []).forEach((f: any) => {
      const coords = f.geometry.coordinates.map((c: [number, number]) => [c[1], c[0]]);
      const col = UTIL_COLORS[f.properties.utility] || '#64748b';
      L.polyline(coords, { color: col, weight: 3, opacity: 0.9 })
        .bindPopup(
          `<div style="font-size:12px;">
            <strong>${f.properties.utility.toUpperCase()} #${f.properties.id}</strong><br/>
            Diameter: ${f.properties.diameter} mm<br/>
            Cover Depth: ${f.properties.depth_mu} ± ${f.properties.depth_sigma} m
          </div>`
        )
        .addTo(routePipesLayerRef.current);
    });

    map.fitBounds(mainLine.getBounds(), { padding: [50, 50] });
  }, [routeResult]);

  return (
    <div className="relative h-[calc(100vh-64px)] w-full bg-slate-100 overflow-hidden">
      {/* Full-Canvas 2D Leaflet OpenStreetMap (Bengaluru Only) */}
      <div className={`w-full h-full z-0 ${pickMode ? 'cursor-crosshair' : ''}`}>
        <div ref={mapContainerRef} className="w-full h-full" />
      </div>

      {/* Google-Maps-Style Floating Route Panel (Top-Left) */}
      <div className="absolute top-4 left-4 z-[400] w-[360px] max-w-[calc(100vw-32px)] bg-white border border-slate-200 rounded-xl shadow-lg p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Bengaluru Route &amp; Pipeline Finder
            </h2>
            <p className="text-[11px] text-slate-500">
              Search any From &amp; To places in Bengaluru or click map
            </p>
          </div>
          <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200">
            BLR Only
          </span>
        </div>

        {/* From Input */}
        <div className="relative">
          <div className="flex items-center gap-1.5 border border-slate-300 rounded-lg px-2.5 py-1.5 bg-slate-50 focus-within:border-blue-500 focus-within:bg-white">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-600 shrink-0" />
            <input
              type="text"
              value={fromQuery}
              onChange={(e) => searchPlaces(e.target.value, 'from')}
              placeholder="From (any place in Bengaluru)..."
              className="w-full text-xs text-slate-800 bg-transparent focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setPickMode(pickMode === 'from' ? null : 'from')}
              title="Click on 2D map to set From"
              className={`p-1 rounded transition-colors ${
                pickMode === 'from' ? 'bg-emerald-600 text-white' : 'text-slate-500 hover:bg-slate-200'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
            </button>
          </div>
          {fromSuggestions.length > 0 && (
            <div className="absolute left-0 right-0 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg max-h-44 overflow-y-auto z-50">
              {fromSuggestions.map((s, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setFromPlace(s);
                    setFromQuery(s.name);
                    setFromSuggestions([]);
                  }}
                  className="w-full text-left px-3 py-2 text-xs text-slate-700 hover:bg-blue-50 flex items-center gap-2 border-b border-slate-100 last:border-0"
                >
                  <MapPin className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                  <span className="truncate">{s.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Map Click Pointer Mode + Swap */}
        <div className="flex items-center justify-between gap-2 pt-0.5">
          <div className="flex items-center bg-slate-100 rounded-md p-0.5 border border-slate-200 text-[11px]">
            <button
              type="button"
              onClick={() => setPickMode('from')}
              className={`px-2 py-0.5 rounded font-medium transition-colors ${
                pickMode === 'from' ? 'bg-emerald-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Click: From (A)
            </button>
            <button
              type="button"
              onClick={() => setPickMode('to')}
              className={`px-2 py-0.5 rounded font-medium transition-colors ${
                pickMode === 'to' ? 'bg-rose-600 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Click: To (B)
            </button>
            <button
              type="button"
              onClick={() => setPickMode(null)}
              className={`px-2 py-0.5 rounded font-medium transition-colors ${
                pickMode === null ? 'bg-slate-700 text-white' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              Pan
            </button>
          </div>
          <button
            type="button"
            onClick={handleSwap}
            title="Swap From and To"
            className="p-1 rounded-md border border-slate-200 hover:bg-slate-100 text-slate-600"
          >
            <ArrowUpDown className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* To Input */}
        <div className="relative">
          <div className="flex items-center gap-1.5 border border-slate-300 rounded-lg px-2.5 py-1.5 bg-slate-50 focus-within:border-blue-500 focus-within:bg-white">
            <span className="w-2.5 h-2.5 rounded-full bg-rose-600 shrink-0" />
            <input
              type="text"
              value={toQuery}
              onChange={(e) => searchPlaces(e.target.value, 'to')}
              placeholder="To (any place in Bengaluru)..."
              className="w-full text-xs text-slate-800 bg-transparent focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setPickMode(pickMode === 'to' ? null : 'to')}
              title="Click on 2D map to set To"
              className={`p-1 rounded transition-colors ${
                pickMode === 'to' ? 'bg-rose-600 text-white' : 'text-slate-500 hover:bg-slate-200'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" />
            </button>
          </div>
          {toSuggestions.length > 0 && (
            <div className="absolute left-0 right-0 mt-1 bg-white border border-slate-200 rounded-lg shadow-lg max-h-44 overflow-y-auto z-50">
              {toSuggestions.map((s, idx) => (
                <button
                  key={idx}
                  type="button"
                  onClick={() => {
                    setToPlace(s);
                    setToQuery(s.name);
                    setToSuggestions([]);
                  }}
                  className="w-full text-left px-3 py-2 text-xs text-slate-700 hover:bg-blue-50 flex items-center gap-2 border-b border-slate-100 last:border-0"
                >
                  <MapPin className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                  <span className="truncate">{s.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Action Button */}
        <button
          type="button"
          onClick={handleFindRouteAndPipelines}
          disabled={loading}
          className="w-full py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-semibold text-xs flex items-center justify-center gap-2 transition-colors"
        >
          {loading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin" />
              <span>Scanning Bengaluru Pipelines...</span>
            </>
          ) : (
            <>
              <Navigation className="w-3.5 h-3.5" />
              <span>Find Route &amp; Underground Pipelines</span>
            </>
          )}
        </button>

        {errorMsg && (
          <div className="p-2 rounded-lg bg-rose-50 border border-rose-200 text-[11px] text-rose-700">
            {errorMsg}
          </div>
        )}

        {/* Results & 3D Handoff */}
        {routeResult && (
          <div className="pt-2 border-t border-slate-200 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="text-slate-500">Route Length:</span>
              <span className="font-mono font-semibold text-slate-900">
                {routeResult.route_length_m >= 1000
                  ? `${(routeResult.route_length_m / 1000).toFixed(2)} km`
                  : `${routeResult.route_length_m.toFixed(0)} m`}
              </span>
            </div>

            <div className="grid grid-cols-4 gap-1.5 text-center">
              <div className="p-1.5 rounded bg-sky-50 border border-sky-200">
                <Droplet className="w-3.5 h-3.5 text-sky-600 mx-auto" />
                <div className="text-xs font-bold text-slate-800">{routeResult.counts.water}</div>
                <div className="text-[10px] text-slate-500">Water</div>
              </div>
              <div className="p-1.5 rounded bg-emerald-50 border border-emerald-200">
                <Activity className="w-3.5 h-3.5 text-emerald-600 mx-auto" />
                <div className="text-xs font-bold text-slate-800">{routeResult.counts.drainage}</div>
                <div className="text-[10px] text-slate-500">Sewer</div>
              </div>
              <div className="p-1.5 rounded bg-rose-50 border border-rose-200">
                <Zap className="w-3.5 h-3.5 text-rose-600 mx-auto" />
                <div className="text-xs font-bold text-slate-800">{routeResult.counts.electrical}</div>
                <div className="text-[10px] text-slate-500">11kV</div>
              </div>
              <div className="p-1.5 rounded bg-amber-50 border border-amber-200">
                <Flame className="w-3.5 h-3.5 text-amber-600 mx-auto" />
                <div className="text-xs font-bold text-slate-800">{routeResult.counts.gas}</div>
                <div className="text-[10px] text-slate-500">Gas</div>
              </div>
            </div>

            <button
              type="button"
              onClick={() => onLoadRouteIn3D(routeResult.utilities_3d, routeResult.label)}
              disabled={routeResult.utilities_3d.length === 0}
              className="w-full py-2 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:bg-slate-400 text-white font-semibold text-xs flex items-center justify-center gap-2 transition-colors"
            >
              <Box className="w-4 h-4 text-blue-400" />
              <span>View Underground 3D of This Route</span>
            </button>
          </div>
        )}
      </div>

      {/* Bottom-Left Compact Utility Legend */}
      <div className="absolute bottom-4 left-4 z-[400] bg-white/95 border border-slate-200 rounded-lg px-3 py-2 shadow-sm flex items-center gap-3 text-[11px] text-slate-700">
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-1 bg-[#0284c7] inline-block" /> Water
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-1 bg-[#10b981] inline-block" /> Sewer
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-1 bg-[#8b5cf6] inline-block" /> Trunk
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-1 bg-[#ef4444] inline-block" /> 11kV Elec
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-1 bg-[#f59e0b] inline-block" /> Gas
        </span>
      </div>
    </div>
  );
};
