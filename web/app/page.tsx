"use client";
import { Energy } from "./Energy";
import { About, Welcome, PrivateMenu } from "./Access";
import dynamic from "next/dynamic";
import { useState, useEffect, useCallback } from "react";
import {
  Info as InfoIcon,
  Lock,
  Map as MapIcon,
  ChartNoAxesColumn,
  BookOpen,
  Search,
  ChevronRight,
  MapPin,
  Layers,
  LocateFixed,
  ArrowLeft,
  ArrowUpRight,
  X,
  Building2,
  ChevronDown,
  TriangleAlert,
} from "lucide-react";
import {
  get,
  Parcel,
  City,
  Stats,
  Source,
  Info,
  Page,
  colors,
  fmt,
  title,
} from "./data";
const Atlas = dynamic(() => import("./Map"), { ssr: false });
function Sources({ rows }: { rows: Source[] }) {
  return rows.map((s) => (
    <a
      className="source"
      key={s.url}
      href={s.url}
      target="_blank"
      rel="noreferrer"
    >
      <span>
        {s.name}
        <small>{s.license}</small>
      </span>
      <ArrowUpRight size={17} />
    </a>
  ));
}
function Grade({ p }: { p: Parcel }) {
  return (
    <span
      className="badge"
      style={{
        background: p.grade ? colors[p.grade] : p.total ? "#b9e2dc" : "#e6edec",
        color: p.grade ? "white" : "#31575a",
      }}
    >
      {p.grade || <Building2 size={17} />}
    </span>
  );
}
type Certificate = {
  scope: "whole_building" | "individual_unit" | "commercial_unit" | "unknown";
  grade: string | null;
  observed: string | null;
};
function CertificateDetails({ parcel }: { parcel: Parcel }) {
  const [open, setOpen] = useState(false);
  const [rows, setRows] = useState<Certificate[] | null>();
  useEffect(() => {
    if (!open || !parcel.total || rows !== undefined) return;
    const c = new AbortController();
    get<{ certificates?: Certificate[] }>("/parcels/" + parcel.id + "/energy", c.signal)
      .then((result) => {
        if (!c.signal.aborted) setRows(result.certificates ?? null);
      })
      .catch(() => {
        if (!c.signal.aborted) setRows(null);
      });
    return () => c.abort();
  }, [open, parcel.id, parcel.total, rows]);
  const labels = {
    whole_building: "Edificio completo",
    individual_unit: "Vivienda",
    commercial_unit: "Local",
    unknown: "Ámbito no especificado",
  };
  const items: Certificate[] = rows ?? (parcel.grade && parcel.total > 0
    ? [{ scope: "whole_building", grade: parcel.grade, observed: parcel.observed }]
    : []);
  return (
    <details className="counts" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Certificados vinculados: {parcel.total}</summary>
      {!parcel.total ? (
        <p>No hay certificados vinculados en este catálogo.</p>
      ) : rows === undefined ? (
        <p role="status">Cargando certificados…</p>
      ) : (
        <>
          {items.map((row, i) => (
            <details
              key={i}
              style={{
                border: "1px solid #dce8e7",
                borderRadius: 8,
                marginTop: 8,
                padding: "8px 12px",
              }}
            >
              <summary style={{ cursor: "pointer" }}>
                {rows ? "Certificado " + (i + 1) : "Certificado de edificio disponible"}
                {" · "}
                <b>{row.grade ? "Letra " + row.grade : "Sin letra registrada"}</b>
              </summary>
              <dl className="counts">
                <div>
                  <dt>Ámbito</dt>
                  <dd>{labels[row.scope]}</dd>
                </div>
                <div>
                  <dt>Fecha registrada</dt>
                  <dd>{row.observed || "No disponible"}</dd>
                </div>
              </dl>
            </details>
          ))}
          {items.length < parcel.total && (
            <p>El catálogo aún no muestra el detalle de todos los certificados.</p>
          )}
        </>
      )}
    </details>
  );
}

export default function Home() {
  const [entered, enter] = useState(false);
  return entered ? <Explorer /> : <Welcome enter={() => enter(true)} />;
}
function Explorer() {
  const [cities, setCities] = useState<City[]>([]),
    [code, city] = useState("28079"),
    [stats, setStats] = useState<Stats>(),
    [info, meta] = useState<Info>();
  const [box, move] = useState(""),
    [query, search] = useState(""),
    [grade, filter] = useState(""),
    [selected, select] = useState<Parcel>(),
    [sources, setSources] = useState<Source[]>([]);
  const [mapRows, draw] = useState<Parcel[]>([]),
    [hits, list] = useState<Parcel[]>([]),
    [offset, more] = useState(0),
    [next, page] = useState<number | null>(null),
    [total, cap] = useState(0),
    [zoom, setZoom] = useState(18),
    [start, setStart] = useState(0);
  const [pending, waiting] = useState(false);
  const [panel, show] = useState(""),
    [reset, center] = useState(0),
    [errors, update] = useState<Record<string, boolean>>({}),
    [attempt, retry] = useState(0),
    [busy, loading] = useState(true),
    [count, expand] = useState(12);
  const moveMap = useCallback((box: string) => {
    move(box);
    setStart(0);
    expand(12);
  }, []);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") show("");
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  const name = cities.find((c) => c.code === code)?.name || "";
  const searching = query.trim().length >= 2;
  const pick = useCallback((p: Parcel) => {
    select(p);
    setSources([]);
  }, []);
  const error = useCallback(
    (key: string, value: boolean) =>
      update((old) => ({ ...old, [key]: value })),
    [],
  );
  useEffect(() => {
    const c = new AbortController();
    error("el catálogo", false);
    get<Info>("/health", c.signal)
      .then(async (info) => {
        const cities = await get<City[]>("/municipalities", c.signal);
        if (!c.signal.aborted) {
          setCities(cities);
          meta(info);
        }
      })
      .catch(() => {
        if (!c.signal.aborted) error("el catálogo", true);
      });
    return () => c.abort();
  }, [attempt, error]);
  useEffect(() => {
    if (!info) return;
    const c = new AbortController();
    error("la cobertura", false);
    setStats(undefined);
    get<Stats>("/stats?code=" + code, c.signal)
      .then(setStats)
      .catch(() => {
        if (!c.signal.aborted) error("la cobertura", true);
      });
    return () => c.abort();
  }, [code, info, error]);
  useEffect(() => {
    error("las fuentes", false);
    if (!selected) return;
    const c = new AbortController();
    get<Source[]>("/parcels/" + selected.id + "/evidence", c.signal)
      .then(setSources)
      .catch(() => {
        if (!c.signal.aborted) error("las fuentes", true);
      });
    return () => c.abort();
  }, [selected, info, error]);
  useEffect(() => {
    error("la lista de parcelas", false);
    if (!box || !info) return;
    const c = new AbortController();
    loading(true);
    if (!start) draw([]);
    get<Page & { total: number }>(
      "/map/view?code=" +
        code +
        "&bbox=" +
        box +
        "&offset=" +
        start +
        (grade ? "&grade=" + grade : ""),
      c.signal,
    )
      .then((r) => {
        if (c.signal.aborted) return;
        draw((old) => (start ? [...old, ...r.items] : r.items));
        cap(r.total);
      })
      .catch(() => {
        if (!c.signal.aborted) error("la lista de parcelas", true);
      })
      .finally(() => {
        if (!c.signal.aborted) loading(false);
      });
    return () => c.abort();
  }, [box, code, grade, start, info, error]);
  useEffect(() => {
    error("la búsqueda", false);
    if (!searching || !info) {
      waiting(false);
      return;
    }
    waiting(true);
    const c = new AbortController();
    const timer = setTimeout(
      () =>
        get<Page>(
          "/search?code=" +
            code +
            "&q=" +
            encodeURIComponent(query.trim()) +
            "&offset=" +
            offset,
          c.signal,
        )
          .then((r) => {
            list((old) => (offset ? [...old, ...r.items] : r.items));
            page(r.next);
            waiting(false);
          })
          .catch(() => {
            if (!c.signal.aborted) {
              waiting(false);
              error("la búsqueda", true);
            }
          }),
      240,
    );
    return () => {
      clearTimeout(timer);
      c.abort();
    };
  }, [query, code, offset, searching, info, error]);
  function change(v: string) {
    search(v);
    select(undefined);
    more(0);
    page(null);
    list([]);
    if (v) {
      filter("");
      setStart(0);
      expand(12);
    }
  }
  function home() {
    moveMap("");
    draw([]);
    change("");
    filter("");
    center((v) => v + 1);
  }
  const rows = searching ? hits : mapRows.slice(0, count);
  return (
    <>
      <header>
        <div className="brand">
          <svg
            width="37"
            height="39"
            viewBox="0 0 38 40"
            fill="none"
            stroke="currentColor"
            strokeWidth="4"
          >
            <path d="M3 35V14L14 8v27M14 8l10 6v21M24 15l10-6v26M3 25l11-6 10 6 10-6" />
          </svg>
          <div>
            Madrid Rehab<small>INTELLIGENCE</small>
          </div>
        </div>
        <nav>
          {[
            ["Mapa", MapIcon],
            ["Cobertura", ChartNoAxesColumn],
            ["Fuentes", BookOpen],
            ["Proyecto", InfoIcon],
            ["Privada", Lock],
          ].map(([label, I]) => (
            <button
              key={String(label)}
              className={(panel || "Mapa") === label ? "active" : ""}
              onClick={() => show(label === "Mapa" ? "" : String(label))}
            >
              <I size={17} />
              {String(label)}
            </button>
          ))}
        </nav>
        <div className="tag">
          <i /> Catálogo público
        </div>
      </header>
      <main>
        <aside>
          <section className="inputs">
            <div className="eyebrow">EXPLORADOR TERRITORIAL</div>
            <h1>Buscar parcelas</h1>
            <label className="field">
              <MapPin />
              <select
                aria-label="Municipio"
                value={code}
                onChange={(e) => {
                  city(e.target.value);
                  home();
                }}
              >
                {cities.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </select>
              <ChevronDown />
            </label>
            <label className="field">
              <Search />
              <input
                aria-label="Buscar"
                placeholder={
                  code === "28079"
                    ? "Dirección o referencia catastral"
                    : "Referencia catastral de parcela"
                }
                value={query}
                maxLength={100}
                onChange={(e) => change(e.target.value)}
              />
              {query && (
                <button aria-label="Limpiar" onClick={() => change("")}>
                  <X size={16} />
                </button>
              )}
            </label>
            {code !== "28079" && (
              <small>
                La búsqueda por dirección solo cubre Madrid capital.
              </small>
            )}
          </section>
          {!info && !errors["el catálogo"] && (
            <p role="status">
              Conectando con el catálogo… El primer acceso puede tardar un
              minuto.
            </p>
          )}
          {Object.values(errors).some(Boolean) && (
            <div role="alert">
              <TriangleAlert size={18} /> No se ha podido cargar{" "}
              {Object.keys(errors)
                .filter((k) => errors[k])
                .join(", ")}
              .{" "}
              <button
                onClick={() => {
                  setStart(0);
                  more(0);
                  meta(undefined);
                  retry((v) => v + 1);
                }}
              >
                Reintentar
              </button>
            </div>
          )}
          {selected ? (
            <section className="detail" key={selected.id}>
              <button className="back" onClick={() => select(undefined)}>
                <ArrowLeft size={17} /> Volver a resultados
              </button>
              <div className="eyebrow">FICHA DOCUMENTAL</div>
              <h2>
                {selected.match || selected.address
                  ? title(selected.match || selected.address || "")
                  : "Parcela en " + name}
              </h2>
              <small>{name}</small>
              <small>
                El marcador indica un punto interior de la parcela.
                {!selected.address && " Sin dirección postal confirmada."}
              </small>
              <h3>Certificación energética</h3>
              <div className="rating">
                <Grade p={selected} />
                <div>
                  {selected.grade
                    ? "Consumo · edificio completo"
                    : "Sin letra de edificio disponible"}
                  <small>
                    {selected.observed
                      ? "Fecha registrada · " + selected.observed
                      : "Sin calificación única mostrable"}
                  </small>
                </div>
              </div>
              <CertificateDetails key={selected.id} parcel={selected} />
              <dl className="counts">
                <div>
                  <dt>De edificio completo</dt>
                  <dd>{selected.whole}</dd>
                </div>
              </dl>
              <details open>
                <summary>Evidencias y fuentes</summary>
                <Sources rows={sources} />
              </details>
            </section>
          ) : (
            <section className="results">
              <h3>
                {searching ? "Resultados de búsqueda" : "En esta zona"}
                <span>
                  {searching ? hits.length : fmt(total)}
                  {searching && next !== null ? "+" : ""}
                </span>
              </h3>
              {!rows.length &&
                !busy &&
                !pending &&
                !Object.values(errors).some(Boolean) && (
                  <p>
                    {searching
                      ? "Sin coincidencias. Comprueba el municipio o la referencia."
                      : "Sin parcelas visibles. Desplaza el mapa o cambia el filtro."}
                  </p>
                )}
              <div
                className="scroll"
                key={query + code + grade + (!searching ? box : "")}
              >
                {rows.map((p) => (
                  <button
                    className="row"
                    key={p.id + p.match}
                    onClick={() => pick(p)}
                  >
                    <Grade p={p} />
                    <span>
                      {p.match || p.address
                        ? title(p.match || p.address || "")
                        : p.id}
                      <small>
                        {p.address ? p.id : name} · {p.total} cert.
                      </small>
                    </span>
                    <ChevronRight size={17} />
                  </button>
                ))}
                {pending && <p>Buscando…</p>}
                {!pending &&
                  (searching ? next !== null : count < total && !busy) && (
                    <button
                      className="more"
                      onClick={() =>
                        searching
                          ? more(next!)
                          : (count + 16 > mapRows.length &&
                              mapRows.length < total &&
                              setStart(mapRows.length),
                            expand(count + 16))
                      }
                    >
                      Ver más resultados
                    </button>
                  )}
              </div>
            </section>
          )}
          <button className="summary" onClick={() => show("Cobertura")}>
            <ChartNoAxesColumn />
            <span>
              {stats ? fmt(stats.parcels) : "…"} parcelas en {name}
              <small>Ver cobertura del municipio</small>
            </span>
            <ChevronRight size={18} />
          </button>
        </aside>
        <article>
          <Atlas
            revision={info?.revision}
            code={code}
            extent={stats?.bounds}
            grade={grade}
            onZoom={setZoom}
            onSelect={pick}
            selected={selected}
            onMove={moveMap}
            reset={reset}
          />
          <div className="tools">
            <Layers size={17} />
            <select
              aria-label="Filtrar por letra"
              value={grade}
              onChange={(e) => {
                change("");
                filter(e.target.value);
                setStart(0);
                expand(12);
              }}
            >
              <option value="">Todas las parcelas</option>
              {Object.keys(colors).map((g) => (
                <option key={g} value={g}>
                  Consumo · letra {g}
                </option>
              ))}
            </select>
          </div>
          <button
            className="center"
            title="Centrar mapa"
            aria-label="Centrar mapa"
            onClick={home}
          >
            <LocateFixed size={19} />
          </button>
          {busy && <div className="notice">Cargando zona…</div>}
          {zoom <= 14 ? (
            <div className="legend density">
              <b>Parcelas por celda{grade ? " · " + grade : ""}</b>
              {["1–3", "4–15", "16–60", "61 o más"].map((l, i) => (
                <small key={l}>
                  <i
                    style={{
                      background: ["#9ccdc4", "#419e93", "#126861", "#083d48"][
                        i
                      ],
                    }}
                  />
                  {l}
                </small>
              ))}
              <small>Acerca para ver parcelas</small>
            </div>
          ) : (
            <div className="legend">
              <b>Consumo · edificio completo</b>
              <div>
                {Object.entries(colors).map(([g, c]) => (
                  <span style={{ background: c }} key={g}>
                    {g}
                  </span>
                ))}
              </div>
              <small>
                <i />
                Con certificado, sin letra visible
              </small>
              <small>
                <i />
                Sin certificado vinculado
              </small>
            </div>
          )}
          <div className="credit">
            <a
              href="https://www.openstreetmap.org/copyright"
              target="_blank"
              rel="noreferrer"
            >
              © OpenStreetMap contributors
            </a>{" "}
            · © Catastro · Ayto. Madrid · Comunidad de Madrid
          </div>
        </article>
      </main>
      {panel && (
        <div className="veil" onClick={() => show("")}>
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-label={panel}
            onClick={(e) => e.stopPropagation()}
          >
            <button
              autoFocus
              aria-label="Cerrar"
              className="close"
              onClick={() => show("")}
            >
              <X />
            </button>
            <div className="eyebrow">MADRID REHAB INTELLIGENCE</div>
            {panel === "Proyecto" ? (
              <About />
            ) : panel === "Privada" ? (
              <PrivateMenu />
            ) : panel === "Cobertura" && !stats ? (
              <p>Cobertura aún no disponible</p>
            ) : panel === "Cobertura" && stats ? (
              <>
                <h2>Cobertura · {name}</h2>
                <small>
                  Parcelas incluidas en el catálogo municipal seleccionado.
                </small>
                {[
                  [stats.parcels, "Parcelas documentadas"],
                  [stats.energy, "Con certificado vinculado"],
                  [stats.whole, "Con certificado de edificio completo"],
                  [stats.rated, "Con letra de consumo visible"],
                ].map(([n, label]) => (
                  <div className="metric" key={label}>
                    {label}
                    <b>{fmt(Number(n))}</b>
                    <div
                      style={{ width: (100 * Number(n)) / stats.parcels + "%" }}
                    />
                  </div>
                ))}
                <Energy
                  cities={cities}
                  visit={(code) => {
                    city(code);
                    home();
                    show("");
                  }}
                />
                <p>
                  La cobertura es parcial. La ausencia de evidencia no demuestra
                  que un certificado no exista.
                </p>
              </>
            ) : (
              <>
                <h2>Fuentes y metodología</h2>
                <p>
                  Integración documental independiente. Geometrías simplificadas
                  para visualización. Las parcelas no equivalen a edificios ni
                  acreditan su estado.
                </p>
                <Sources rows={info?.sources || []} />
                <p>
                  Solo se muestran letras de consumo de edificio completo. Las
                  fechas son las registradas en origen, sin inferir vigencia.
                </p>
              </>
            )}
            <small>
              {info && (
                <>
                  Catálogo {info.version} · Preparado el {info.date}
                </>
              )}
            </small>
          </section>
        </div>
      )}
    </>
  );
}
