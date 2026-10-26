"use client"

import * as React from "react"
import {
  GeoJSONSource,
  LngLatBounds,
  Map as MapLibreMap,
  NavigationControl,
  Popup,
  setWorkerUrl,
  type MapLayerMouseEvent,
} from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"

import type { RealtyProperty } from "@/lib/realty-types"

type ObjectsMapProps = {
  items: RealtyProperty[]
  selectedId: number | null
  onSelect: (id: number) => void
}

/** OpenFreeMap dark — бесплатные векторные тайлы, без API-ключа.
 *  Worker копируется в /public/maplibre (см. scripts/copy-maplibre-worker.mjs) —
 *  иначе Next/Turbopack монтирует карту, но тайлы не запрашиваются.
 */
const STYLE_URL = "https://tiles.openfreemap.org/styles/dark"
setWorkerUrl("/maplibre/maplibre-gl-worker.mjs")

const SOURCE_ID = "properties"
const CLUSTER_LAYER = "properties-clusters"
const CLUSTER_COUNT_LAYER = "properties-cluster-count"
const POINT_LAYER = "properties-points"

function formatPrice(value: number | null | undefined) {
  if (value == null) return "—"
  return new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency: "RUB",
    maximumFractionDigits: 0,
  }).format(value)
}

function sourceKind(sources: string[]): "ads" | "torgi" | "both" {
  const set = new Set(sources)
  const hasAds = set.has("ads")
  const hasTorgi = set.has("torgi")
  if (hasAds && hasTorgi) return "both"
  if (hasTorgi) return "torgi"
  return "ads"
}

function sourceLabel(kind: string) {
  if (kind === "torgi") return "Торги"
  if (kind === "both") return "Объявления + Торги"
  return "Объявления"
}

function escapeHtml(value: string) {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
}

function toFeatureCollection(items: RealtyProperty[]): GeoJSON.FeatureCollection {
  const features: GeoJSON.Feature[] = []
  for (const item of items) {
    if (item.lat == null || item.lng == null) continue
    const kind = sourceKind(item.sources || [])
    features.push({
      type: "Feature",
      id: item.id,
      geometry: {
        type: "Point",
        coordinates: [item.lng, item.lat],
      },
      properties: {
        id: item.id,
        address: item.address,
        title: item.current_title || item.address,
        priceLabel: formatPrice(item.current_price),
        areaLabel: item.area ? `${item.area} м²` : "",
        sourceKind: kind,
        sourceLabel: sourceLabel(kind),
        imageUrl: item.current_image_url || "",
      },
    })
  }
  return { type: "FeatureCollection", features }
}

function ensureLayers(map: MapLibreMap) {
  if (map.getSource(SOURCE_ID)) return

  map.addSource(SOURCE_ID, {
    type: "geojson",
    data: { type: "FeatureCollection", features: [] },
    cluster: true,
    clusterMaxZoom: 14,
    clusterRadius: 52,
    promoteId: "id",
  })

  // Слои поверх базового стиля OpenFreeMap
  map.addLayer({
    id: CLUSTER_LAYER,
    type: "circle",
    source: SOURCE_ID,
    filter: ["has", "point_count"],
    paint: {
      "circle-color": [
        "step",
        ["get", "point_count"],
        "#0ea5e9",
        25,
        "#0284c7",
        80,
        "#0369a1",
      ],
      "circle-radius": ["step", ["get", "point_count"], 18, 25, 24, 80, 30],
      "circle-opacity": 0.92,
      "circle-stroke-width": 2,
      "circle-stroke-color": "#0f172a",
    },
  })

  map.addLayer({
    id: CLUSTER_COUNT_LAYER,
    type: "symbol",
    source: SOURCE_ID,
    filter: ["has", "point_count"],
    layout: {
      "text-field": ["get", "point_count_abbreviated"],
      "text-size": 12,
      "text-allow-overlap": true,
    },
    paint: {
      "text-color": "#f8fafc",
    },
  })

  map.addLayer({
    id: POINT_LAYER,
    type: "circle",
    source: SOURCE_ID,
    filter: ["!", ["has", "point_count"]],
    paint: {
      "circle-color": [
        "case",
        ["boolean", ["feature-state", "selected"], false],
        "#fbbf24",
        ["==", ["get", "sourceKind"], "torgi"],
        "#f97316",
        ["==", ["get", "sourceKind"], "both"],
        "#a78bfa",
        "#38bdf8",
      ],
      "circle-radius": [
        "case",
        ["boolean", ["feature-state", "selected"], false],
        10,
        7,
      ],
      "circle-stroke-width": 2,
      "circle-stroke-color": "#0f172a",
      "circle-opacity": 0.95,
    },
  })
}

export function ObjectsMap({ items, selectedId, onSelect }: ObjectsMapProps) {
  const containerRef = React.useRef<HTMLDivElement | null>(null)
  const mapRef = React.useRef<MapLibreMap | null>(null)
  const popupRef = React.useRef<Popup | null>(null)
  const onSelectRef = React.useRef(onSelect)
  const itemsRef = React.useRef(items)
  const [mapReady, setMapReady] = React.useState(false)
  const [status, setStatus] = React.useState<"loading" | "ready" | "error">("loading")
  const [error, setError] = React.useState<string | null>(null)
  const fittedKeyRef = React.useRef("")
  const prevSelectedRef = React.useRef<number | null>(null)

  onSelectRef.current = onSelect
  itemsRef.current = items

  const syncData = React.useCallback((map: MapLibreMap) => {
    ensureLayers(map)
    const collection = toFeatureCollection(itemsRef.current)
    const source = map.getSource(SOURCE_ID) as GeoJSONSource | undefined
    if (!source) return
    source.setData(collection)

    const key = collection.features
      .map((f) => String(f.id))
      .sort()
      .join(",")
    if (key && key !== fittedKeyRef.current) {
      fittedKeyRef.current = key
      if (collection.features.length === 1) {
        const coords = (collection.features[0].geometry as GeoJSON.Point).coordinates as [
          number,
          number,
        ]
        map.easeTo({ center: coords, zoom: 14 })
      } else if (collection.features.length > 1) {
        const bounds = new LngLatBounds()
        for (const feature of collection.features) {
          bounds.extend((feature.geometry as GeoJSON.Point).coordinates as [number, number])
        }
        const mobile = typeof window !== "undefined" && window.innerWidth < 768
        map.fitBounds(bounds, {
          padding: mobile
            ? { top: 120, bottom: 120, left: 28, right: 28 }
            : { top: 96, bottom: 48, left: 48, right: 48 },
          maxZoom: 13,
          duration: 600,
        })
      }
    }
  }, [])

  React.useEffect(() => {
    if (!containerRef.current || mapRef.current) return

    setStatus("loading")
    setError(null)

    const map = new MapLibreMap({
      container: containerRef.current,
      style: STYLE_URL,
      center: [37.62, 55.75],
      zoom: 9,
      attributionControl: { compact: true },
    })

    map.addControl(new NavigationControl({ showCompass: false }), "bottom-right")
    popupRef.current = new Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 12,
      maxWidth: "240px",
      className: "maps-popup-dark",
    })

    const failTimer = window.setTimeout(() => {
      if (!map.isStyleLoaded()) {
        setStatus("error")
        setError(
          "Стиль OpenFreeMap не загрузился. Проверьте /maplibre/maplibre-gl-worker.mjs и доступ к tiles.openfreemap.org"
        )
      }
    }, 20000)

    const onReady = () => {
      try {
        ensureLayers(map)
        syncData(map)
        setMapReady(true)
        setStatus("ready")
        setError(null)
        map.resize()
      } catch (e) {
        setStatus("error")
        setError(e instanceof Error ? e.message : "Ошибка инициализации слоёв карты")
      }
    }

    map.on("load", onReady)
    // Если стиль перезагрузится — наши GeoJSON-слои пропадут, восстанавливаем.
    map.on("style.load", onReady)

    map.on("error", (e) => {
      const msg = e.error?.message || "Ошибка MapLibre"
      if (/openfreemap|style|tiles/i.test(msg)) {
        setStatus("error")
        setError(msg)
      }
    })

    map.on("click", CLUSTER_LAYER, (e: MapLayerMouseEvent) => {
      const feature = e.features?.[0]
      if (!feature || feature.geometry.type !== "Point") return
      const clusterId = feature.properties?.cluster_id as number | undefined
      const source = map.getSource(SOURCE_ID) as GeoJSONSource | undefined
      if (clusterId == null || !source) return
      const coords = feature.geometry.coordinates as [number, number]
      void source.getClusterExpansionZoom(clusterId).then((zoom) => {
        map.easeTo({ center: coords, zoom })
      })
    })

    map.on("click", POINT_LAYER, (e: MapLayerMouseEvent) => {
      const id = Number(e.features?.[0]?.properties?.id)
      if (!Number.isFinite(id)) return
      onSelectRef.current(id)
    })

    map.on("mouseenter", CLUSTER_LAYER, () => {
      map.getCanvas().style.cursor = "pointer"
    })
    map.on("mouseleave", CLUSTER_LAYER, () => {
      map.getCanvas().style.cursor = ""
    })
    map.on("mouseenter", POINT_LAYER, (e: MapLayerMouseEvent) => {
      map.getCanvas().style.cursor = "pointer"
      const feature = e.features?.[0]
      if (!feature || feature.geometry.type !== "Point" || !popupRef.current) return
      const coords = feature.geometry.coordinates as [number, number]
      const price = escapeHtml(String(feature.properties?.priceLabel ?? "—"))
      const title = escapeHtml(String(feature.properties?.title ?? ""))
      const address = escapeHtml(String(feature.properties?.address ?? ""))
      const area = escapeHtml(String(feature.properties?.areaLabel ?? ""))
      const source = escapeHtml(String(feature.properties?.sourceLabel ?? ""))
      const imageUrl = String(feature.properties?.imageUrl ?? "")
      const safeImage =
        imageUrl.startsWith("http://") || imageUrl.startsWith("https://")
          ? escapeHtml(imageUrl)
          : ""
      const media = safeImage
        ? `<div style="width:100%;height:88px;overflow:hidden;border-radius:6px;margin-bottom:8px;background:#1e293b"><img src="${safeImage}" alt="" style="width:100%;height:100%;object-fit:cover"/></div>`
        : ""
      popupRef.current
        .setLngLat(coords)
        .setHTML(
          `<div style="font-size:12px;line-height:1.35;color:#e2e8f0;min-width:180px;max-width:240px">${media}<strong style="color:#f8fafc;font-size:13px">${price}</strong><div style="margin-top:4px;color:#f8fafc">${title}</div><div style="margin-top:2px;color:#94a3b8">${address}${area ? ` · ${area}` : ""}</div><div style="margin-top:6px;color:#cbd5e1">${source}</div></div>`
        )
        .addTo(map)
    })
    map.on("mouseleave", POINT_LAYER, () => {
      map.getCanvas().style.cursor = ""
      popupRef.current?.remove()
    })

    const ro = new ResizeObserver(() => map.resize())
    ro.observe(containerRef.current)
    mapRef.current = map

    return () => {
      window.clearTimeout(failTimer)
      ro.disconnect()
      popupRef.current?.remove()
      popupRef.current = null
      map.remove()
      mapRef.current = null
      setMapReady(false)
    }
  }, [syncData])

  React.useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map) return
    syncData(map)
  }, [items, mapReady, syncData])

  React.useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map || !map.getSource(SOURCE_ID)) return

    const prev = prevSelectedRef.current
    if (prev != null) {
      try {
        map.setFeatureState({ source: SOURCE_ID, id: prev }, { selected: false })
      } catch {
        // ignore
      }
    }
    if (selectedId != null) {
      try {
        map.setFeatureState({ source: SOURCE_ID, id: selectedId }, { selected: true })
      } catch {
        // ignore
      }
    }
    prevSelectedRef.current = selectedId

    if (selectedId == null) return
    const selected = items.find((item) => item.id === selectedId)
    if (!selected || selected.lat == null || selected.lng == null) return
    map.easeTo({
      center: [selected.lng, selected.lat],
      zoom: Math.max(map.getZoom(), 12),
      duration: 450,
    })
  }, [selectedId, items, mapReady])

  const pointsCount = items.filter((i) => i.lat != null && i.lng != null).length

  return (
    <div className="absolute inset-0 z-0 h-full w-full bg-slate-950">
      <div ref={containerRef} className="absolute inset-0 h-full w-full" />
      {status === "loading" ? (
        <div className="pointer-events-none absolute inset-x-0 bottom-20 z-10 mx-auto max-w-sm rounded-lg border border-slate-700 bg-slate-900/90 px-3 py-2 text-center text-sm text-slate-200 shadow">
          Загрузка OpenFreeMap Dark…
        </div>
      ) : null}
      {error ? (
        <div className="absolute inset-x-0 bottom-20 z-10 mx-auto max-w-md rounded-lg border border-red-800 bg-slate-950/95 px-3 py-2 text-center text-sm text-red-300 shadow">
          {error}
        </div>
      ) : null}
      {status === "ready" && pointsCount === 0 ? (
        <div className="pointer-events-none absolute inset-x-0 bottom-20 z-10 mx-auto max-w-sm rounded-lg border border-slate-700 bg-slate-900/90 px-3 py-2 text-center text-sm text-slate-300 shadow">
          Нет объектов с координатами по фильтру
        </div>
      ) : null}
      <style>{`
        .maps-popup-dark .maplibregl-popup-content {
          background: #0f172a;
          color: #e2e8f0;
          border: 1px solid #334155;
          border-radius: 8px;
          padding: 8px 10px;
          box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
        }
        .maps-popup-dark .maplibregl-popup-tip {
          border-top-color: #0f172a;
        }
        @media (max-width: 767px) {
          .maplibregl-ctrl-bottom-right,
          .maplibregl-ctrl-bottom-left {
            bottom: 5.75rem !important;
          }
          .maplibregl-ctrl-top-right,
          .maplibregl-ctrl-top-left {
            top: 6.5rem !important;
          }
        }
      `}</style>
    </div>
  )
}
