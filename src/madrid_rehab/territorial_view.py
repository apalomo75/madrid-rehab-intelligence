"""Private bilingual workbench for territorial rehabilitation intelligence."""

import base64
import json
import os
from dataclasses import replace
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from shapely import orient_polygons
from shapely.geometry import mapping, shape

from . import session45_geography as geo
from . import territorial_summary
from .i18n import language

SOURCE_NAMES = {"plan_rehabilita": "Plan Rehabilita", "prtr": "PRTR"}
SOURCE_URLS = {
    "plan_rehabilita": (
        "https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/"
        "dataset.iam?id=00000009-b145-11ea-a01e-ecb1d753f6e8"
    ),
    "prtr": "https://www.comunidad.madrid/vivienda/ayudas-rehabilitacion-edificios",
}


def _snapshot_root():
    value = os.environ.get("MADRID_REHAB_TERRITORIAL_DIR")
    return Path(value) if value else territorial_summary.DEFAULT


def territorial_ready():
    """Check the local data contract without materializing geography."""
    return territorial_summary.summary_ready(_snapshot_root())


def _label(es, en):
    return en if language() == "en" else es


def _number(value, decimals=0):
    if value is None:
        return "—"
    formatted = f"{value:,.{decimals}f}"
    if language() == "es":
        return formatted.translate(str.maketrans({",": ".", ".": ","}))
    return formatted


def _euro(value):
    return "—" if value is None else f"{_number(value, 2)} €"


def _programme(code):
    if code == "PLAN_REHABILITA":
        return "Plan Rehabilita"
    return code


def _period(row):
    if row["year"] is None:
        return _label("Fecha de concesión no informada", "Grant date unavailable")
    return str(row["year"])


def _slice_key(row):
    return row["aggregation"], row["programme"], row["year"]


def _record_by_territory(rows, source, slice_key):
    return {
        row["territory_id"]: row
        for row in rows
        if row["source"] == source and _slice_key(row) == slice_key
    }


def _coverage_text(row):
    if row is None or row["amount_coverage"] is None:
        return _label("Cobertura monetaria no disponible", "Monetary coverage unavailable")
    percentage = _number(100 * row["amount_coverage"])
    return _label(
        f"{percentage} % de expedientes con importe",
        f"{percentage}% of cases with an amount",
    )


def _render_metrics(row, source, totals):
    if row is None:
        st.info(
            _label(
                "Sin cobertura documentada para esta fuente y selección.",
                "No documented coverage for this source and selection.",
            )
        )
        return
    amount_label = (
        _label("Ayuda municipal revisada", "Revised municipal grant amount")
        if source == "plan_rehabilita"
        else _label("Importe concedido", "Approved grant amount")
    )
    first, second, third = st.columns(3)
    first.metric(
        _label("Expedientes confirmados", "Confirmed cases"), _number(row["confirmed_cases"])
    )
    second.metric(amount_label, _euro(row["granted_amount"]), help=_coverage_text(row))
    third.metric(_label("Parcelas vinculadas", "Linked parcels"), _number(row["confirmed_parcels"]))
    years = [record["year"] for record in totals if record["year"] is not None]
    if row["year"] is not None:
        years = [row["year"]]
    if years:
        min_year, max_year = min(years), max(years)
        period_label = str(min_year) if min_year == max_year else f"{min_year}–{max_year}"
        period_text = _label(
            f"Ediciones de convocatoria {period_label}", f"Call editions {period_label}"
        )
    else:
        period_text = _label("Fecha de concesión no informada", "Grant date unavailable")
    last_update = row["source_updated_at"]
    caption = f"{SOURCE_NAMES[source]} · {period_text} · {_coverage_text(row)}"
    if last_update:
        caption += _label(
            f" · Actualización de fuente {last_update}", f" · Source update {last_update}"
        )
    st.caption(caption)


def _render_comparison(rows, zone, source, programme):
    comparisons = [
        row
        for row in rows
        if row["territory_id"] == zone
        and row["source"] == source
        and (programme is None or row["programme"] == programme)
        and row["aggregation"] == ("period" if source == "plan_rehabilita" else "programme_total")
    ]
    if not comparisons:
        return
    st.subheader(_label("Programas y periodos", "Programmes and periods"))
    columns = {
        _label("Programa", "Programme"): lambda row: _programme(row["programme"]),
        _label("Periodo", "Period"): _period,
        _label("Expedientes", "Cases"): lambda row: _number(row["confirmed_cases"]),
        _label("Parcelas", "Parcels"): lambda row: _number(row["confirmed_parcels"]),
        _label("Importe documentado", "Documented amount"): lambda row: _euro(
            row["granted_amount"]
        ),
        _label("Cobertura de importe", "Amount coverage"): lambda row: (
            "—" if row["amount_coverage"] is None else f"{_number(row['amount_coverage'] * 100)} %"
        ),
    }
    frame = pd.DataFrame(
        [{label: formatter(row) for label, formatter in columns.items()} for row in comparisons]
    )
    st.dataframe(frame, hide_index=True, width="stretch")
    st.caption(
        _label(
            "Los expedientes y parcelas distintos se calculan en cada nivel. "
            "Las filas de periodos y programas pueden compartir parcelas.",
            "Distinct cases and parcels are calculated at each level. "
            "Period and programme rows may share parcels.",
        )
    )


ALL = "all"
AREA_KEYS = ("territorial_municipality", "territorial_district", "territorial_neighborhood")


@st.cache_data(show_spinner=False)
def _features_for_chart(features):
    return {
        key: mapping(orient_polygons(shape(polygon), exterior_cw=True))
        for key, polygon in features.items()
    }


def _state_key(key):
    return key + "_value"


def _select(label, options, key, *, format_func=str, disabled=False, on_change=None):
    labels = {value: format_func(value) for value in options}
    canonical = _state_key(key)
    value = st.session_state.get(canonical)
    st.session_state[key] = value if value in options else options[0]

    def remember():
        st.session_state[canonical] = st.session_state[key]
        if on_change:
            on_change()

    return st.selectbox(
        label,
        options,
        key=key,
        format_func=labels.__getitem__,
        disabled=disabled,
        on_change=remember,
    )


def _area_controls(territories):
    municipios = {
        x["municipality_code"]: x["territory_name"]
        for x in territories.values()
        if x["territory_level"] == "municipality"
    }
    municipio = _select(
        _label("Municipio", "Municipality"),
        (ALL, *sorted(municipios, key=lambda x: municipios[x].casefold())),
        AREA_KEYS[0],
        format_func=lambda value: _label("Toda la Comunidad de Madrid", "Madrid Region")
        if value == ALL
        else municipios[value],
        on_change=_reset_area_children,
    )
    districts = {
        x["district_code"]: x["territory_name"]
        for x in territories.values()
        if x["territory_level"] == "district" and x["municipality_code"] == municipio
    }
    district = _select(
        _label("Distrito", "District"),
        (ALL, *districts),
        AREA_KEYS[1],
        format_func=lambda value: _label("Todos los distritos", "All districts")
        if value == ALL
        else districts[value],
        disabled=not districts,
        on_change=_reset_neighborhood,
    )
    neighborhoods = {
        key.split(":", 1)[1]: x["territory_name"]
        for key, x in territories.items()
        if district != ALL
        and x["territory_level"] == "neighborhood"
        and x["municipality_code"] == municipio
        and x["district_code"] == district
    }
    neighborhood = _select(
        _label("Barrio", "Neighbourhood"),
        (ALL, *neighborhoods),
        AREA_KEYS[2],
        format_func=lambda value: _label("Todos los barrios", "All neighbourhoods")
        if value == ALL
        else neighborhoods[value],
        disabled=not neighborhoods,
    )
    return geo.area_key(municipio, district, neighborhood)


def _reset_neighborhood():
    st.session_state[_state_key(AREA_KEYS[2])] = ALL


def _reset_area_children():
    st.session_state[_state_key(AREA_KEYS[1])] = ALL
    _reset_neighborhood()


def _map_scope(territories, zone):
    area = territories[zone]
    children = [key for key, node in territories.items() if node["parent_id"] == zone]
    if children:
        return children
    parent = area["parent_id"]
    if area["territory_level"] == "municipality":
        return [zone]
    return [key for key, node in territories.items() if node["parent_id"] == parent]


def _map_chart(features, territories, map_ids, zone, values, legend):
    chosen = alt.selection_point(
        name="territory_pick", fields=["territory_id"], on="click", toggle=False, clear=False
    )
    records = [
        {
            "type": "Feature",
            "geometry": features[key],
            "territory_id": key,
            "territory": territories[key]["territory_name"],
            "value": values[key] if values.get(key) is not None else -1,
            "value_display": _number(values.get(key)),
            "active": key == zone,
        }
        for key in map_ids
        if key in features
    ]
    # A local data URI preserves nested GeoJSON and allows a single selectable Vega view.
    encoded = base64.b64encode(json.dumps(records, separators=(",", ":")).encode()).decode()
    chart = (
        alt.Chart(
            alt.UrlData(
                url="data:application/json;base64," + encoded, format=alt.DataFormat(type="json")
            )
        )
        .mark_geoshape(cursor="pointer")
        .encode(
            color=alt.condition(
                "datum.value >= 0",
                alt.Color(
                    "value:Q",
                    title=legend,
                    scale=alt.Scale(scheme="tealblues", domainMin=0),
                    legend=alt.Legend(orient="bottom", gradientLength=145),
                ),
                alt.value("#dbe7ee"),
            )
            if values
            else alt.value("#8ac7c7"),
            stroke=alt.condition("datum.active", alt.value("#5d348a"), alt.value("#fff")),
            strokeWidth=alt.condition("datum.active", alt.value(2.5), alt.value(0.85)),
            tooltip=[
                alt.Tooltip("territory:N", title=_label("Territorio", "Territory")),
                *([alt.Tooltip("value_display:N", title=legend)] if legend else []),
            ],
        )
        .add_params(chosen)
        .project(type="mercator")
        .properties(
            width=680,
            height=475,
            description=_label(
                "Mapa interactivo de límites oficiales", "Interactive map of official boundaries"
            ),
        )
        .configure_view(stroke=None)
    )
    return chart.to_dict()


def _pick_map(key, territories, allowed):
    state = st.session_state.get(key, {})
    points = state.get("selection", {}).get("territory_pick", [])
    if not points or points[0].get("territory_id") not in allowed:
        return
    selected = points[0]["territory_id"]
    for field, value in zip(AREA_KEYS, geo.area_chain(territories, selected), strict=True):
        st.session_state[_state_key(field)] = value


def _historical_controls(rows):
    source = _select(
        _label("Histórico en el mapa", "History on the map"),
        ("prtr", "plan_rehabilita"),
        "territorial_source",
        format_func=SOURCE_NAMES.__getitem__,
    )
    if source == "prtr":
        programme = _select(
            _label("Programa", "Programme"),
            (ALL, *territorial_summary.PRTR_PROGRAMMES),
            "territorial_prtr_programme",
            format_func=lambda item: _label("Todos los programas", "All programmes")
            if item == ALL
            else item,
        )
        return source, ("source_total", None, None) if programme == ALL else (
            "programme_total",
            programme,
            None,
        )
    years = sorted(
        {
            row["year"]
            for row in rows
            if row["source"] == "plan_rehabilita"
            and row["aggregation"] == "period"
            and row["year"] is not None
        }
    )
    # The canonical widget value is stable across languages and source switches.
    edition = _select(
        _label("Edición de convocatoria", "Call edition"),
        (ALL, *map(str, years)),
        "territorial_plan_year",
        format_func=lambda item: _label("Todas las ediciones", "All editions")
        if item == ALL
        else item,
    )
    return source, ("source_total", None, None) if edition == ALL else (
        "period",
        "PLAN_REHABILITA",
        int(edition),
    )


def _funding_panel(programs, year):
    from .session45_funding import funding_status_label

    if not programs:
        st.info(
            _label(
                "No hay financiación documentada para esta selección en el catálogo revisado.",
                "The reviewed catalogue has no documented funding for this selection.",
            )
        )
    if programs:
        st.caption(
            _label(
                "Importes a la escala del programa indicado. Los plazos reflejan la fecha de comprobación.",
                "Amounts apply at the programme's stated scale. Deadlines reflect the verification date.",
            )
        )
    years = (year,) if year else (2027, 2028)
    if programs and not any(p.accepts_applications(y) for p in programs for y in years):
        st.caption(
            _label(
                "El catálogo no acredita un plazo de nuevas solicitudes en este horizonte.",
                "The catalogue shows no verified new application window in this horizon.",
            )
        )
    for program in programs:
        st.markdown(f"**{program.name}**")
        st.caption(
            f"{funding_status_label(program.status, language())} · {program.authority} · "
            f"{program.identifier}"
        )
        for field in ("description", "territory_label", "territorial_certainty", "nature"):
            value = program.localized(field, language())
            if value:
                st.write(value)
        if program.opens_on or program.closes_on:
            st.caption(
                _label("Solicitudes", "Applications")
                + f" · {program.opens_on or '—'} → {program.closes_on or '—'}"
            )

        def year_text(years):
            return ", ".join(map(str, years)) or "—"

        st.caption(
            f"{_label('Año presupuestario', 'Budget year')} {year_text(program.budget_years)} · "
            f"{_label('Ejecución', 'Execution')} {year_text(program.execution_years)} · "
            f"{_label('Tramitación', 'Administration')} {year_text(program.administrative_years)}"
        )
        if program.budget_eur is not None:
            st.write(
                f"{_label('Presupuesto documentado', 'Documented budget')} · "
                f"{_euro(program.budget_eur)}"
            )
        for period, amount in program.annual_budget_eur:
            if year is None or year == period:
                st.write(f"{period} · {_euro(amount)}")
        for es, en, field in (
            ("Beneficiarios", "Eligible recipients", "beneficiaries"),
            ("Requisitos", "Requirements", "requirements"),
        ):
            value = program.localized(field, language())
            if value:
                st.markdown(f"**{_label(es, en)}** · {value}")
        published = f" · {program.published_on}" if program.published_on else ""
        st.link_button(
            f"{_label('Fuente oficial', 'Official source')}{published} · "
            f"{_label('Comprobada', 'Checked')} {program.checked_on}",
            program.url,
        )
        for idx, url in enumerate(program.extra_sources, start=1):
            st.link_button(
                f"{_label('Documento oficial adicional', 'Additional official document')} {idx}",
                url,
            )
        st.divider()


def _directory_panel(directory, kind, municipality, district, neighborhood):
    from .session45_professionals import professionals_for_zone

    links = {
        "office": _label("Oficina localizada", "Office location"),
        "declared_service": _label("Cobertura declarada", "Declared service area"),
        "managed_community": _label(
            "Comunidad gestionada documentada", "Documented managed property"
        ),
        "awarded_work": _label("Obra adjudicada documentada", "Documented contract award"),
        "completed_work": _label("Obra ejecutada documentada", "Documented completed works"),
        "documented_project": _label("Proyecto documentado", "Documented project"),
        "unknown": _label("Relación desconocida", "Unknown relationship"),
    }
    matches = professionals_for_zone(
        directory,
        kind=kind,
        municipality=municipality,
        district=district,
        neighborhood=neighborhood,
    )
    if not matches:
        st.info(
            _label(
                "Sin vínculos profesionales verificados para este nivel territorial.",
                "No verified professional links at this territorial level.",
            )
        )
        return
    matches = sorted(
        matches,
        key=lambda match: not any(link.kind not in {"office", "unknown"} for link in match.links),
    )
    st.caption(
        _label(
            f"{len(matches)} entidades con evidencia en la selección. La oficina indica dónde contactar.",
            f"{len(matches)} organisations with evidence in this area. Office locations show where to contact them.",
        )
    )
    page_size = 8
    if len(matches) > page_size:
        scope = geo.area_key(municipality or ALL, district or ALL, neighborhood or ALL)
        page = _select(
            _label("Página del directorio", "Directory page"),
            tuple(range(1, (len(matches) - 1) // page_size + 2)),
            f"territorial_directory_{kind}_{scope}",
        )
        matches = matches[(page - 1) * page_size : page * page_size]
    for match in matches:
        person = match.professional
        st.markdown(f"**{person.name}**")
        if person.legal_name and person.legal_name != person.name:
            st.caption(person.legal_name)
        for values in (
            (person.address, person.postal_code, person.office_municipality),
            (person.phone, person.email),
            (person.services_en or person.services) if language() == "en" else person.services,
        ):
            if any(values):
                st.text(" · ".join(filter(None, values)))
        if person.company_tax_id:
            nif_source = person.field_sources.get("company_tax_id", person.source_url)
            st.caption(
                f"{_label('NIF empresarial', 'Business tax ID')} · {person.company_tax_id}"
                f" · [{_label('Fuente', 'Source')}]({nif_source})"
            )
        for link in match.links:
            quality = (
                _label("Fuente documental", "Documentary source")
                if link.quality == "documented"
                else _label("Declaración propia", "Self-reported")
            )
            link_label = links[link.kind]
            if link.kind == "declared_service" and link.neighborhood:
                link_label = _label(
                    "Servicio declarado en el barrio", "Declared neighbourhood service"
                )
            st.markdown(
                f"{link_label} · {link.area_name} · {quality}"
                + (f" · {link.occurred_on}" if link.occurred_on else "")
                + f" · [{_label('Evidencia territorial', 'Territorial evidence')}]({link.source_url})"
            )
            note = (link.note_en or link.note) if language() == "en" else link.note
            if note:
                st.caption(note)
        st.markdown(f"[{_label('Web profesional', 'Professional website')}]({person.website})")
        st.caption(
            f"[{_label('Fuente de contacto', 'Contact source')}]({person.source_url}) · "
            f"{_label('Verificada', 'Verified')} {person.verified_on}"
        )
        st.divider()


def _parcels_panel(zone, district, neighborhood):
    if not zone.startswith(("district:", "neighborhood:", "municipality:28079")):
        return
    try:
        refs = geo.confirmed_plan_parcels()
    except (OSError, ValueError, KeyError):
        return
    if district:
        refs = refs.loc[refs.district_code.eq(district)]
    if neighborhood:
        refs = refs.loc[refs.neighborhood_code.eq(neighborhood)]
    if refs.empty:
        return
    st.caption(
        _label(
            "Parcelas con vínculo documental de Plan Rehabilita en esta zona.",
            "Parcels with a documented Plan Rehabilita link in this area.",
        )
    )
    ref = _select(
        _label("Referencia catastral", "Cadastral reference"),
        (ALL, *sorted(refs.parcel_ref14.dropna())),
        "territorial_parcel_ref",
        format_func=lambda value: _label("Seleccionar parcela", "Select parcel")
        if value == ALL
        else value,
    )
    if ref != ALL:
        st.link_button(
            _label("Consultar parcela en Catastro", "Look up parcel in Cadastre"),
            "https://www1.sedecatastro.gob.es/CYCBienInmueble/OVCListaBienes.aspx"
            f"?RC1={ref[:7]}&RC2={ref[7:]}",
        )


def _observation(observations, totals, zone):
    from .session45_potential import Observation

    current = observations.get(zone, Observation())
    history = totals.get(zone)
    if current.residential is not None and history is not None:
        return replace(current, historical_cases=history["confirmed_cases"])
    return current


def _potential_panel(observations, totals, zone, year):
    from .session45_potential import HORIZONS, calculate_potential

    obs = _observation(observations, totals, zone)
    results = {period: calculate_potential(obs, years=period) for period in HORIZONS}
    windows = (year,) if year else (2027, 2028)
    coverage_label = _label("Cobertura ponderada", "Weighted coverage")
    common_coverage = len({result.coverage for result in results.values()}) == 1
    with st.container(key="territorial_potential_horizons"):
        for card, (period, result) in zip(st.columns(3), results.items(), strict=True):
            title = "–".join(map(str, period))
            card.metric(title, _number(result.score, 1) if result.score is not None else "—")
            if not common_coverage:
                card.caption(f"{coverage_label} · {_number(result.coverage * 100)} %")
    if common_coverage:
        st.caption(f"{coverage_label} · {_number(results[windows].coverage * 100)} %")
    result = results[windows]
    if result.score is None:
        st.info(
            _label(
                "Índice sin calcular. Faltan componentes comparables para puntuar esta zona.",
                "Index unavailable. Comparable components are missing for this area.",
            )
        )
    labels = {
        "funding": _label("Financiación y elegibilidad", "Funding and eligibility"),
        "need": _label("Necesidad por antigüedad", "Need based on age"),
        "history": _label("Actividad histórica", "Historical activity"),
        "ecosystem": _label("Ecosistema profesional", "Professional ecosystem"),
    }
    st.markdown(
        "\n".join(
            f"- **{labels[key]}** · "
            + (
                _label("Sin dato comparable", "Comparable data unavailable")
                if value is None
                else f"{_number(value, 1)} / 100"
            )
            for key, value in result.components.items()
        )
    )
    _methodology(result)


def _methodology(result):
    with st.expander(_label("¿Cómo calculamos el potencial?", "How is potential calculated?")):
        st.markdown(
            _label(
                """
La puntuación de 0 a 100 suma cuatro factores ponderados. Los pesos iniciales son
40 % financiación y elegibilidad, 30 % necesidad, 20 % actividad histórica y 10 %
ecosistema profesional. La cobertura suma los pesos de los factores observados. Un factor
ausente queda sin puntuación y el índice solo se publica con los cuatro factores.

- **Necesidad.** Porcentaje de objetos residenciales anteriores a 1980 entre los que tienen
  fecha de inicio. Se exigen al menos 30 fechas y un 80 % de cobertura. Los CEEE de edificio
  completo se muestran por separado porque son una muestra.
- **Histórico.** Expedientes Plan Rehabilita con parcela confirmada por cada 100 objetos
  residenciales de Catastro en Madrid. Diez expedientes por cien equivalen al máximo de
  100 puntos. Se comparan ámbitos administrativos equivalentes con el mismo contrato.
- **Financiación.** El catálogo mantiene convocatorias, proyectos presupuestarios y ejecución
  por separado. Repartos sin acreditar y requisitos de inmuebles no se convierten en puntos.
- **Profesionales.** Una oficina, un servicio declarado y un proyecto documentado son
  evidencias distintas. Esta muestra carece de cobertura comparable para puntuar.
- **Sensibilidad.** El modelo desplaza diez puntos porcentuales hacia cada factor en cuatro
  escenarios y comprueba el efecto de los pesos. El índice es exploratorio y carece de
  validación predictiva sobre concesiones u obras.
            """,
                """
The 0–100 score adds four weighted factors. The initial weights are 40% funding and
eligibility, 30% need, 20% historical activity and 10% professional ecosystem. Coverage
adds the weights of observed factors. A missing factor has no score, and the overall score
requires all four factors.

- **Need.** Share of residential objects built before 1980 among those with a start date.
  At least 30 dates and 80% date coverage are required. Whole-building energy certificates
  are shown separately because they cover a sample.
- **History.** Plan Rehabilita cases with confirmed parcels per 100 residential cadastral
  objects in Madrid. Ten cases per hundred correspond to the maximum of 100 points.
  Comparisons use equivalent administrative areas covered by the same data contract.
- **Funding.** The catalogue separates calls, draft budgets and execution. Undocumented
  allocations and property-specific requirements do not contribute points.
- **Professionals.** An office, a declared service area and a documented project are different
  forms of evidence. This sample lacks comparable coverage for scoring.
- **Sensitivity.** The model shifts ten percentage points towards each factor in four
  scenarios and checks the effect of the weights. The index is exploratory and has no
  predictive validation for grants or works.
            """,
            )
        )
        if result.sensitivity_bounds:
            bounds = result.sensitivity_bounds
            names = [
                _label("Pesos iniciales", "Initial weights"),
                _label("Más financiación", "More weight on funding"),
                _label("Más necesidad", "More weight on need"),
                _label("Más actividad histórica", "More weight on history"),
                _label("Más ecosistema profesional", "More weight on ecosystem"),
            ]
            if bounds:
                st.caption(
                    _label(
                        "Intervalos teóricos al variar pesos y factores ausentes. No estiman resultados.",
                        "Theoretical bounds as weights and missing factors vary. They do not estimate outcomes.",
                    )
                )
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                _label("Escenario", "Scenario"): name,
                                _label(
                                    "Intervalo teórico", "Theoretical range"
                                ): f"{_number(low, 1)} – {_number(high, 1)}",
                            }
                            for name, (low, high) in zip(names, bounds.values())
                        ]
                    ),
                    hide_index=True,
                )


def _buildings_panel(obs, source, metrics, rows, zone, district, neighborhood, programme):
    st.subheader(_label("Parque residencial observado", "Observed residential stock"))
    for label, value in (
        (
            _label("Objetos catastrales residenciales", "Residential cadastral objects"),
            obs.residential,
        ),
        (_label("Con fecha", "With construction date"), obs.dated),
        (_label("Anteriores a 1980", "Pre-1980"), obs.pre_1980),
        (
            _label("CEEE de edificio completo con letra", "Graded whole-building certificates"),
            obs.whole_building_certificates,
        ),
        (
            _label("CEEE de edificio completo E–G", "Whole-building certificates rated E–G"),
            obs.whole_building_efg,
        ),
    ):
        st.markdown(f"- **{label}** · {_number(value)}")
    if obs.residential is None:
        st.caption(
            _label(
                "El parque residencial carece de cobertura suficiente a este nivel.",
                "Residential stock coverage is unavailable at this level.",
            )
        )
    else:
        st.caption(
            _label(
                "Catastro y CEEE en sus ámbitos originales. Los certificados observados cubren una "
                "muestra y varios certificados pueden corresponder a una misma parcela.",
                "Cadastre and certificates retain their original scope. Observed certificates cover a "
                "sample and several certificates may belong to a single parcel.",
            )
        )
    if obs.historical_rate is not None:
        st.caption(
            _label(
                "Expedientes Plan Rehabilita por 100 objetos residenciales",
                "Plan Rehabilita cases per 100 residential objects",
            )
            + f" · {_number(obs.historical_rate, 2)}"
        )
    st.subheader(_label("Ayudas históricas", "Historical grants"))
    row = metrics.get(zone)
    totals = [
        record
        for record in rows
        if record["territory_id"] == zone
        and record["source"] == source
        and record["aggregation"] == "period"
    ]
    _render_metrics(row, source, totals)
    if row and row.get("location_quality") in {"municipal_spatial", "municipality_spatial_B"}:
        st.caption(
            _label(
                "Ámbito de actuación municipal verificado espacialmente. Sin atribución a parcela.",
                "Spatially verified municipality of activity. Parcel attribution is unavailable.",
            )
        )
    _render_comparison(rows, zone, source, programme)
    _parcels_panel(zone, district, neighborhood)
    st.link_button(
        _label("Fuente de ayudas históricas", "Historical grants source"), SOURCE_URLS[source]
    )


def _communities_panel(zone):
    from .session46_communities import load_summary

    with st.expander(
        _label("Comunidades y subvenciones BDNS", "Owners’ associations and BDNS grants")
    ):
        snapshot = _optional(
            load_summary,
            {},
            _label(
                "El agregado privado de comunidades no supera la verificación.",
                "The private owners’ association summary failed validation.",
            ),
        )
        area = snapshot.get("areas", {}).get(zone, {})
        totals = snapshot.get("metrics", {}) if zone == geo.REGION else {}
        for source, fields in (
            (
                totals,
                (
                    (
                        "communities_identified",
                        "Comunidades identificadas",
                        "Identified owners’ associations",
                    ),
                    (
                        "nifs_queried",
                        "NIF consultados en BDNS en el piloto",
                        "Tax IDs queried in the BDNS pilot",
                    ),
                    ("grants_retrieved", "Concesiones BDNS recuperadas", "BDNS grants retrieved"),
                    (
                        "relevant_grants",
                        "Concesiones del Plan Regional de Ascensores 2023",
                        "2023 Regional Elevator Plan grants",
                    ),
                ),
            ),
            (
                area,
                (
                    (
                        "linked_communities",
                        "Comunidades con actuación localizada",
                        "Associations with a verified work location",
                    ),
                    (
                        "linked_grants",
                        "Concesiones con actuación localizada",
                        "Grants with a verified work location",
                    ),
                    (
                        "duplicate_plan_grants",
                        "Coincidencias documentales con Plan Rehabilita",
                        "Documentary matches with Plan Rehabilita",
                    ),
                ),
            ),
        ):
            for key, es, en in fields:
                if source.get(key) is not None:
                    st.markdown(f"- **{_label(es, en)}** · {_number(source[key])}")
        if not any(area.get(key) is not None for key in ("linked_communities", "linked_grants")):
            st.caption(
                _label(
                    "La muestra todavía carece de un agregado de actuaciones verificadas para esta zona.",
                    "The sample has no verified works aggregate for this area yet.",
                )
            )
        st.caption(
            _label(
                "Piloto de verificación documental. Sus recuentos se consultan por separado de las ayudas históricas.",
                "Documentary verification pilot. Its counts are shown separately from historical grants.",
            )
        )


def _optional(call, default, error_label):
    try:
        return call()
    except (OSError, ValueError, TypeError, KeyError):
        st.caption(error_label)
        return default


def _year_label(year):
    return "2027–2028" if year == ALL else year


def _present_map(territories, features, zone, layer, metrics, observations, year, source):
    from .session45_funding import funding_for_area
    from .session45_potential import calculate_potential

    ids = _map_scope(territories, zone)
    values = {}
    legend = None
    if layer == "history":
        legend = _label("Expedientes históricos", "Historical cases")
        values = {key: metrics[key]["confirmed_cases"] for key in ids if key in metrics}
    elif layer == "need":
        legend = _label("Anteriores a 1980 (%)", "Pre-1980 (%)")
        values = {
            key: calculate_potential(observations[key], years=(2027,)).components["need"]
            for key in ids
            if key in observations
        }
    elif layer == "funding":
        legend = _label(
            "Programas con ámbito local identificado", "Programmes with identified local scope"
        )
        for key in ids:
            area = territories[key]
            if area["territory_level"] != "municipality":
                continue
            code = area["municipality_code"]
            records = {
                program.identifier
                for program in funding_for_area(year, code)
                if code in program.municipality_codes
                and program.territory_scope in {"municipal", "targeted"}
                and code not in program.partial_municipality_codes
            }
            if records:
                values[key] = len(records)
    if layer != "boundaries" and not values:
        values = dict.fromkeys(ids)
    polygons = _features_for_chart({key: features[key] for key in ids if key in features})
    spec = _map_chart(polygons, territories, ids, zone, values, legend)
    key = f"territorial_map_{zone}"
    with st.container(key="territorial_map_view"):
        st.vega_lite_chart(
            spec=spec,
            use_container_width=False,
            key=key,
            selection_mode="territory_pick",
            on_select=lambda: _pick_map(key, territories, ids),
        )
    if legend:
        st.caption(
            _label(
                "Gris indica dato ausente en la capa. Pulsa un territorio para abrir su ficha.",
                "Grey marks missing layer data. Select an area to open its profile.",
            )
        )
    else:
        st.caption(
            _label(
                "Pulsa un territorio para abrir su ficha.", "Select an area to open its profile."
            )
        )
    if layer == "funding":
        st.caption(
            _label(
                "El color indica programas de ámbito municipal. Consulta en la ficha los ámbitos "
                "parciales, como Peralejo, y los programas autonómicos y estatales.",
                "Colour indicates municipality-level programmes. See the profile for partial "
                "areas such as Peralejo and for regional and national programmes.",
            )
        )
    if layer == "history" and zone == geo.REGION and source == "prtr":
        st.caption(
            _label(
                "El mapa regional PRTR usa un único corte espacial municipal. La ficha de Madrid "
                "usa expedientes con parcela vinculada.",
                "The regional PRTR map uses a single spatial municipal snapshot. The Madrid "
                "profile uses cases with linked parcels.",
            )
        )
    if layer == "need" and zone == geo.REGION:
        st.caption(
            _label(
                "Madrid usa agregados catastrales. Los municipios piloto usan objetos INSPIRE Building.",
                "Madrid uses cadastral aggregates. The pilot municipalities use INSPIRE Building objects.",
            )
        )


def render_territorial_intelligence():
    """Present one private map and a single location profile."""
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        return
    from .session45_funding import funding_for_area
    from .session45_potential import load_observations
    from .session46_directory import load_reviewed_directory

    st.html("""
        <style>
          .st-key-territorial_map_view [data-testid="stVegaLiteChart"] {
            width: 100% !important;
            min-width: 0;
            overflow: hidden;
          }
          .st-key-territorial_map_view svg.marks {
            display: block;
            width: 100% !important;
            height: auto !important;
          }
          @media (max-width: 640px) {
            .st-key-territorial_potential_horizons [data-testid="stHorizontalBlock"] {
              flex-wrap: nowrap;
            }
            .st-key-territorial_potential_horizons [data-testid="stColumn"] {
              min-width: 0;
              flex: 1 1 0 !important;
            }
          }
        </style>
    """)
    st.title(_label("Inteligencia territorial", "Territorial Intelligence"))
    st.caption(
        _label("Rehabilitación residencial · 2027–2028", "Residential rehabilitation · 2027–2028")
    )
    try:
        summary, geometry, _ = territorial_summary.load_summary(_snapshot_root())
    except (OSError, ValueError, KeyError):
        st.warning(
            _label(
                "El agregado territorial local no está disponible o no supera la verificación.",
                "The local territorial summary is unavailable or failed validation.",
            )
        )
        return
    empty_region = {
        geo.REGION: {
            "territory_name": "Comunidad de Madrid",
            "territory_level": "region",
            "parent_id": None,
            "municipality_code": None,
            "district_code": None,
        }
    }
    regional = _optional(
        geo.regional_layer,
        (empty_region, {}, []),
        _label(
            "La capa regional complementaria no está disponible.",
            "The supplementary regional layer is unavailable.",
        ),
    )
    territories, features, rows = geo.combine(summary, geometry, regional)
    observations = _optional(
        load_observations,
        {},
        _label(
            "Los indicadores de parque y CEEE no están disponibles en esta instalación.",
            "Stock and certificate indicators are unavailable in this installation.",
        ),
    )
    left, right = st.columns((1.45, 1), gap="large")
    with left:
        with st.popover(_label("Elegir zona", "Choose area")):
            zone = _area_controls(territories)
        municipality, district, neighborhood = (
            None if value == ALL else value for value in geo.area_chain(territories, zone)
        )
        year_selection = _select(
            _label("Horizonte", "Horizon"),
            (ALL, "2027", "2028"),
            "territorial_horizon",
            format_func=_year_label,
        )
        year = None if year_selection == ALL else int(year_selection)
        layers = {
            "history": _label("Ayudas históricas", "Historical grants"),
            "need": _label("Antigüedad residencial", "Residential age"),
            "funding": _label("Financiación futura", "Future funding"),
            "boundaries": _label("Solo límites", "Boundaries only"),
        }
        layer = _select(
            _label("Capa del mapa", "Map layer"),
            tuple(layers),
            "territorial_map_layer",
            format_func=layers.__getitem__,
        )
        with st.expander(_label("Filtro de ayudas históricas", "Historical grant filter")):
            source, slice_key = _historical_controls(rows)
        metrics = _record_by_territory(rows, source, slice_key)
        map_metrics = (
            _record_by_territory(regional[2], source, slice_key)
            if zone == geo.REGION and source == "prtr" and regional[2]
            else metrics
        )
        _present_map(territories, features, zone, layer, map_metrics, observations, year, source)

    with right:
        area = territories[zone]
        st.subheader(
            _label("Comunidad de Madrid", "Madrid Region")
            if zone == geo.REGION
            else area["territory_name"]
        )
        levels = {
            "region": _label("Comunidad autónoma", "Autonomous region"),
            "municipality": _label("Municipio", "Municipality"),
            "district": _label("Distrito · Madrid", "District · Madrid"),
            "neighborhood": _label("Barrio", "Neighbourhood")
            + " · "
            + territories.get(f"district:{district}", {}).get("territory_name", "Madrid"),
        }
        st.caption(levels[area["territory_level"]])
        if (
            municipality
            and not district
            and not any(area["parent_id"] == zone for area in territories.values())
        ):
            st.caption(
                _label(
                    "El detalle geográfico acreditado llega al municipio.",
                    "Verified geographic detail is available at municipality level.",
                )
            )
        sections = {
            "potential": _label("Potencial", "Potential"),
            "funding": _label("Financiación", "Funding"),
            "buildings": _label("Edificios", "Buildings"),
            "administrator": _label("Administradores", "Administrators"),
            "contractor": _label("Rehabilitadores", "Contractors"),
        }
        section = _select(
            _label("Ficha de zona", "Area profile"),
            tuple(sections),
            "territorial_section",
            format_func=sections.__getitem__,
        )
        plan_totals = _record_by_territory(rows, "plan_rehabilita", ("source_total", None, None))
        if section == "potential":
            _potential_panel(observations, plan_totals, zone, year)
        elif section == "funding":
            _funding_panel(funding_for_area(year, municipality, district, neighborhood), year)
        elif section == "buildings":
            _buildings_panel(
                _observation(observations, plan_totals, zone),
                source,
                metrics,
                rows,
                zone,
                district,
                neighborhood,
                slice_key[1],
            )
            _communities_panel(zone)
        else:
            directory, audit = _optional(
                lambda: load_reviewed_directory(territories),
                ((), {}),
                _label(
                    "El directorio privado no supera la verificación.",
                    "The private directory failed validation.",
                ),
            )
            if any(key.endswith("_malformed_batches") for key in audit):
                st.caption(
                    _label(
                        "Una fuente local del directorio quedó fuera por un fallo de validación.",
                        "A local directory source was excluded after a validation failure.",
                    )
                )
            _directory_panel(directory, section, municipality, district, neighborhood)
