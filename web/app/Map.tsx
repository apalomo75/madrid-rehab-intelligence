import { ParcelTiles } from "./ParcelTiles";
import L from "leaflet";
import { useEffect, useRef, useState } from "react";
import { Parcel, centers, get } from "./data";
import { Maximize2 } from "lucide-react";
type Props = {
  revision?: string;
  code: string;
  extent?: number[];
  grade: string;
  selected?: Parcel;
  onSelect: (p: Parcel) => void;
  onMove: (box: string) => void;
  onZoom: (z: number) => void;
  reset: number;
};
export default function MapView({
  revision,
  code,
  extent,
  grade,
  selected,
  onSelect,
  onMove,
  onZoom,
  reset,
}: Props) {
  const node = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const [retry, refresh] = useState(0);
  const [partial, incomplete] = useState(false);
  const [issue, warn] = useState("");
  const [offline, unavailable] = useState(false);
  const [overlap, choose] = useState<Parcel[]>([]);
  const [tiles, fetching] = useState(false);

  useEffect(() => {
    const m = L.map(node.current!, {
      zoomControl: false,
      attributionControl: false,
      minZoom: 9,
      maxZoom: 20,
      preferCanvas: true,
      zoomAnimation: false,
      fadeAnimation: false,
    }).setView(centers[code], 18);
    map.current = m;
    L.control.zoom({ position: "topright" }).addTo(m);
    L.control.scale({ imperial: false, position: "bottomright" }).addTo(m);
    unavailable(false);
    const base = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxNativeZoom: 19,
      maxZoom: 20,
      keepBuffer: 1,
      updateWhenIdle: true,
      className: "context",
    });
    base.on("tileerror", () => unavailable(true)).addTo(m);
    let timer: ReturnType<typeof setTimeout>;
    function update() {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (node.current) node.current.dataset.zoom = String(m.getZoom());
        onZoom(m.getZoom());
        onMove(m.getBounds().toBBoxString());
      }, 100);
    }
    m.on("moveend", update);
    update();
    const obs = new ResizeObserver(() => m.invalidateSize());
    obs.observe(node.current!);
    return () => {
      clearTimeout(timer);
      obs.disconnect();
      m.remove();
      map.current = null;
    };
  }, [code, onMove, onZoom, reset]);
  useEffect(() => {
    const m = map.current!;
    if (!revision) return;
    const filter = grade ? "&grade=" + grade : "";
    const failed = new Set<HTMLElement>();
    incomplete(false);
    const overlay = new ParcelTiles(
      "/map/tiles/{z}/{x}/{y}.png?code=" +
        code +
        filter +
        "&v=" +
        encodeURIComponent(revision),
      {
        minZoom: 9,
        maxZoom: 20,
        updateWhenIdle: true,
        keepBuffer: 1,
        opacity: 0.87,
        zIndex: 5,
        className: "energy",
      },
    );
    warn("");
    choose([]);
    overlay
      .on("tileunload", (e: L.TileEvent) => {
        if (failed.delete(e.tile)) incomplete(failed.size > 0);
      })
      .on("loading", () => fetching(true))
      .on("load", () => fetching(false))
      .on("tileerror", (e: L.TileEvent) => {
        failed.add(e.tile);
        incomplete(true);
      })
      .addTo(m);
    let request: AbortController | undefined;
    const cancel = () => {
      request?.abort();
      choose([]);
    };
    const hit = (e: L.LeafletMouseEvent) => {
      cancel();
      warn("");
      if (m.getZoom() <= 14) {
        m.setView(e.latlng, 16);
        return;
      }
      const c = new AbortController();
      request = c;
      get<Parcel[]>(
        "/map/pick?code=" +
          code +
          "&lon=" +
          e.latlng.lng +
          "&lat=" +
          e.latlng.lat +
          filter,
        c.signal,
      )
        .then((rows) => {
          if (c.signal.aborted) return;
          if (rows.length === 1) onSelect(rows[0]);
          else choose(rows);
        })
        .catch(() => {
          if (!c.signal.aborted) warn("No se pudo consultar la parcela");
        });
    };
    m.on("movestart", cancel).on("click", hit);
    return () => {
      request?.abort();
      m.off("movestart", cancel).off("click", hit);
      overlay.remove();
      overlay.off();
    };
  }, [code, grade, onSelect, reset, revision, retry]);
  useEffect(() => {
    if (!selected || selected.code !== code) return;
    const m = map.current!;
    const c = new AbortController();
    const layer = L.layerGroup().addTo(m);
    choose([]);
    get<GeoJSON.Geometry>(
      "/map/geometry/" + selected.id + "?code=" + code,
      c.signal,
    )
      .then((g) => {
        if (c.signal.aborted) return;
        const poly = L.geoJSON(g, {
          interactive: false,
          style: { weight: 3.5, color: "#062f40", fillOpacity: 0 },
        }).addTo(layer);
        const b = poly.getBounds();
        const size = m.getSize();
        // Limit the footprint to roughly half the viewport, including on mobile.
        const z = Math.min(
          18,
          m.getBoundsZoom(b, false, size.multiplyBy(0.52)),
        );
        const current = m.getZoom();
        const target =
          current > 18 && m.getBounds().pad(-0.24).contains(b)
            ? current
            : Math.min(z, current < 15 ? 18 : current);
        if (current !== target || !m.getBounds().pad(-0.18).contains(b))
          m.setView(b.getCenter(), target, { animate: false });
        L.marker([selected.lat, selected.lon], {
          keyboard: false,
          interactive: false,
          icon: L.divIcon({ className: "pin", iconSize: [18, 18] }),
        }).addTo(layer);
      })
      .catch(() => {
        if (!c.signal.aborted) warn("Geometría no disponible");
      });
    return () => {
      c.abort();
      layer.remove();
    };
  }, [selected, code, reset]);
  return (
    <>
      <div
        id="map"
        ref={node}
        role="region"
        aria-label="Mapa interactivo de parcelas"
        aria-busy={tiles}
      />
      <button
        className="municipal"
        aria-label="Vista municipal"
        title="Vista municipal"
        disabled={!extent}
        onClick={() =>
          extent &&
          map.current?.fitBounds(
            [
              [extent[1], extent[0]],
              [extent[3], extent[2]],
            ],
            { padding: [24, 24] },
          )
        }
      >
        <Maximize2 size={18} />
      </button>
      {(issue || offline || partial) && (
        <div className="map-warning" role="status">
          {issue} {offline && "Fondo de calles incompleto"}{" "}
          {partial && (
            <>
              Faltan parcelas en el mapa.{" "}
              <button onClick={() => refresh((v) => v + 1)}>
                Reintentar capa
              </button>
            </>
          )}
        </div>
      )}
      {overlap.length > 1 && (
        <div className="overlap">
          Selecciona una referencia
          {overlap.map((p) => (
            <button key={p.id} onClick={() => onSelect(p)}>
              {p.id}
            </button>
          ))}
        </div>
      )}
    </>
  );
}
