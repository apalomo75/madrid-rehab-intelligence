"""Private archive MVP integrated into the existing Streamlit routes."""

import math
import sqlite3

import pandas as pd
import pydeck as pdk
import streamlit as st
from pyproj import Transformer

from .s71_web_data import EVIDENCE_LIMIT, PORTAL_LIMIT, Catalog, enabled


@st.cache_data(show_spinner=False)
def coverage(revision):
    return Catalog().coverage()


@st.cache_data(show_spinner=False)
def parcel_lookup(revision, scope, rc14):
    return Catalog().parcel_layers(scope, rc14)


def map_points(portals):
    transform = Transformer.from_crs(25830, 4326, always_xy=True)
    for row in portals:
        x, y = row["easting"], row["northing"]
        if x is None or y is None or not all(math.isfinite(v) for v in (x, y)):
            continue
        lon, lat = transform.transform(x, y)
        if -5 < lon < -2 and 39 < lat < 42:
            yield {"lat": lat, "lon": lon}


def render_portals(catalog, scopes):
    if not scopes:
        st.info("El catálogo no contiene ámbitos consultables.")
        return
    scope = st.selectbox(
        "Municipio · código INE", scopes, index=scopes.index("28079") if "28079" in scopes else 0
    )
    query = st.text_input("Dirección parcial o identificador exacto", max_chars=120)
    page = st.number_input(
        "Página de portales", min_value=1, value=1, step=1, key=f"s71-portal-page-{scope}-{query}"
    )
    portals, more = catalog.portals(scope, query, (page - 1) * PORTAL_LIMIT)
    if not portals:
        st.info("No se encontraron portales para esta página y filtro.")
        return
    st.caption(
        f"{len(portals)} referencias de portal en esta página"
        + (" · hay más resultados" if more else "")
    )
    points = list(map_points(portals))
    if points:
        frame = pd.DataFrame(points)
        st.pydeck_chart(
            pdk.Deck(
                layers=[
                    pdk.Layer(
                        "ScatterplotLayer",
                        frame,
                        get_position="[lon, lat]",
                        get_radius=18,
                        get_fill_color=[0, 122, 114, 175],
                    )
                ],
                initial_view_state=pdk.ViewState(
                    latitude=frame.lat.mean(), longitude=frame.lon.mean(), zoom=11
                ),
                map_style=None,
            ),
            key="s71_portal_map",
            height=420,
        )
    position = st.selectbox(
        "Portal para consultar su evidencia",
        range(len(portals)),
        format_func=lambda i: f"{portals[i]['address'] or 'Sin dirección literal'} · "
        f"{portals[i]['namespace']}:{portals[i]['identifier']}",
    )
    portal = portals[position]
    st.dataframe(pd.DataFrame([portal]), hide_index=True)
    portal_id = f"{portal['namespace']}:{portal['identifier']}"
    references = catalog.portal_parcels(scope, portal_id)
    if references:
        st.caption("Referencias parcelarias declaradas en la fuente AD del portal.")
        st.dataframe(pd.DataFrame(references), hide_index=True)
        for ref in dict.fromkeys(row["rc14_AD"] for row in references):
            st.button(
                f"Consultar capas de la parcela {ref}",
                key=f"s71_parcel_link_{ref}",
                on_click=open_parcel,
                args=(scope, ref),
            )
    event_page = st.number_input(
        "Página de evidencias",
        min_value=1,
        value=1,
        step=1,
        key=f"s71-event-page-{scope}-{portal_id}",
    )
    events, events_more = catalog.events(scope, portal_id, (event_page - 1) * EVIDENCE_LIMIT)
    if events:
        st.dataframe(pd.DataFrame(events), hide_index=True)
        st.caption(
            "Cada fila conserva el estado de enlace y el localizador de origen."
            + (" Hay más evidencias." if events_more else "")
        )
    else:
        st.info("Sin evidencias para esta página de la referencia seleccionada.")


def open_parcel(scope, rc14):
    st.session_state["s71_archive_section"] = "Energía y parcela"
    st.session_state["s71_parcel_scope"] = scope
    st.session_state["s71_parcel_ref"] = rc14


def render():
    if not enabled():
        return
    catalog = Catalog()
    try:
        if not catalog.ready():
            st.error("No se encuentra una base con el contrato de lectura S71.")
            return
        revision = catalog.path.stat().st_mtime_ns
        st.title("Archivo documental S71")
        section = st.radio(
            "Consulta",
            ("Calidad y cobertura", "Portales", "Energía y parcela", "Edificios"),
            horizontal=True,
            key="s71_archive_section",
        )
        if section == "Calidad y cobertura":
            closure, totals, families = coverage(revision)
            a, b, c = st.columns(3)
            a.metric("Familias consultables", len({r["family"] for r in families}))
            b.metric("Recursos cerrados en S71", closure["resources"])
            c.metric("Puentes de fuente cotejados", totals.get("exact_source_bridge", 0))
            st.caption(
                "Las filas de capa pueden incluir agregados, muestras y representaciones alternativas."
            )
            st.dataframe(pd.DataFrame(families), hide_index=True)
        elif section == "Portales":
            scopes = catalog.scopes()
            render_portals(catalog, scopes)
        elif section == "Energía y parcela":
            with st.form("s71-parcel"):
                ine = st.text_input(
                    "Código INE del municipio", value="28079", max_chars=5, key="s71_parcel_scope"
                )
                rc14 = st.text_input(
                    "Referencia catastral de parcela", max_chars=14, key="s71_parcel_ref"
                )
                submit = st.form_submit_button("Consultar capas")
            if submit:
                rows, unavailable = parcel_lookup(revision, ine.strip(), rc14.strip().upper())
                st.caption(
                    "Ámbito parcelario. Los certificados conservan su propio alcance y procedencia."
                )
                if rows:
                    st.dataframe(pd.DataFrame(rows).drop(columns="file"), hide_index=True)
                else:
                    st.info("Sin evidencia en las capas consultadas para esa clave exacta.")
                if unavailable:
                    st.warning(
                        f"{len(unavailable)} capas no están disponibles en esta instalación."
                    )
        else:
            from .municipal_navigation import covered_municipalities, render_explorer

            territories = covered_municipalities()
            if territories.empty:
                st.info("No hay capas físicas BU disponibles en esta instalación.")
                return
            options = territories.set_index("municipality_code")["name"].to_dict()
            code = st.selectbox(
                "Municipio de la capa física",
                list(options),
                format_func=options.__getitem__,
                key="s71_bu_municipality",
            )
            st.caption(
                "Capas físicas del visor catastral. Selecciona «Objetos BU independientes» para ver edificios."
            )
            render_explorer(code, options[code])
    except (OSError, sqlite3.Error, ValueError):
        st.error(
            "No se ha podido consultar el archivo S71. Comprueba el catálogo y sus dependencias locales."
        )
