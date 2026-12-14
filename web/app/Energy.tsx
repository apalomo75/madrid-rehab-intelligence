import { useEffect, useState } from "react";
import { City, Stats, fmt, get } from "./data";

export function Energy({
  cities,
  visit,
}: {
  cities: City[];
  visit: (code: string) => void;
}) {
  const [data, setData] = useState<Record<string, Stats>>({});
  const [metric, setMetric] = useState<"energy" | "whole" | "rated">("energy");
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      fail(false);
      for (const city of cities) {
        try {
          const stats = await get<Stats>(
            "/stats?code=" + city.code,
            controller.signal,
          );
          if (controller.signal.aborted) return;
          setData((old) => ({ ...old, [city.code]: stats }));
        } catch {
          if (!controller.signal.aborted) fail(true);
          return;
        }
      }
    }
    load();
    return () => controller.abort();
  }, [cities, attempt]);
  return (
    <>
      <h3>Panorama energético</h3>
      <label>
        Porcentaje de parcelas del catálogo
        <select
          className="indicator"
          value={metric}
          onChange={(e) => setMetric(e.target.value as typeof metric)}
        >
          <option value="energy">Con algún certificado vinculado</option>
          <option value="whole">Con certificado de edificio completo</option>
          <option value="rated">Con letra de consumo visible</option>
        </select>
      </label>
      <small>
        Las barras muestran cuánta información hay, no qué municipio consume
        menos. Pulsa un municipio para abrir su mapa.
      </small>
      {cities.map(({ code, name }) => {
        const s = data[code];
        if (!s)
          return (
            <p key={code}>
              {name} · {failed ? "Sin consultar" : "Consultando…"}
            </p>
          );
        const percent = (100 * s[metric]) / s.parcels;
        return (
          <button className="compare" key={code} onClick={() => visit(code)}>
            <span>{name} ↗</span>
            <strong>{percent.toFixed(1).replace(".", ",")} %</strong>
            <span className="track">
              <span style={{ width: percent + "%" }} />
            </span>
            <small>
              {fmt(s[metric])} de {fmt(s.parcels)} parcelas
            </small>
          </button>
        );
      })}
      {failed && (
        <button className="back" onClick={() => retry((v) => v + 1)}>
          Comparación incompleta · Reintentar
        </button>
      )}
    </>
  );
}
