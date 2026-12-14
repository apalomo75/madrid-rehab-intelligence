"use client";
import { useState } from "react";
import { ArrowRight, Building2, MapPinned, LockKeyhole } from "lucide-react";

const modules = [
  [
    "El proyecto en cifras",
    "¿Cuánta información hemos reunido y qué seguimos comprobando en cada municipio?",
  ],
  [
    "Observatorio",
    "Compara la antigüedad de los edificios y su consumo energético por zona.",
  ],
  [
    "Obras e inspecciones",
    "Distingue las obligaciones de inspección de los resultados y sigue el historial de cada expediente.",
  ],
  [
    "Ayudas públicas",
    "Consulta convocatorias, plazos y cantidades concedidas. Una concesión por sí sola no acredita el pago.",
  ],
  [
    "Empresas y profesionales",
    "Busca profesionales por especialidad y zona de actividad, con los datos de contacto autorizados.",
  ],
  [
    "Relaciones documentales",
    "Descubre qué documentos vinculan una obra con un edificio o una empresa.",
  ],
  [
    "Oportunidades",
    "Combina criterios de ubicación, antigüedad y energía para comparar zonas.",
  ],
  [
    "Investigación y calidad",
    "Revisa fuentes, posibles coincidencias y datos pendientes de comprobar.",
  ],
];
const contact = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim();
export function PrivateMenu() {
  return (
    <>
      <h2>Área privada</h2>
      <p>
        Herramientas en desarrollo para usuarios autorizados. Puedes solicitar
        acceso para cuando estén disponibles.
      </p>
      {modules.map(([name, description]) => (
        <details key={name}>
          <summary>{name}</summary>
          <p>{description}</p>
          <p>Acceso privado · En desarrollo</p>
          {contact && /^[^\s@?&#]+@[^\s@?&#]+\.[^\s@?&#]+$/.test(contact) ? (
            <a href={"mailto:" + contact}>Solicitar acceso a {contact}</a>
          ) : (
            <small>El canal de solicitudes aún no está disponible.</small>
          )}
        </details>
      ))}
    </>
  );
}

export function About() {
  return (
    <>
      <h2>Sobre el proyecto</h2>
      <p>
        ¿Qué sabemos de la energía de los edificios de una calle? La información
        suele estar repartida entre varios registros. Madrid Rehab Intelligence
        reúne parcelas del Catastro, el callejero del Ayuntamiento de Madrid y
        certificados energéticos de la Comunidad de Madrid.
      </p>
      <p>
        Busca una parcela, consulta sus fuentes o compara la cobertura de seis
        municipios. La búsqueda por dirección está disponible en Madrid capital.
      </p>
      <p>
        Una parcela puede tener varios edificios. La falta de datos no demuestra
        que falte un certificado. El mapa es orientativo y no sustituye una
        certificación oficial.
      </p>
      <p>
        Proyecto personal e independiente. Construido con Next.js, TypeScript,
        FastAPI y Leaflet sobre mapas de OpenStreetMap.
      </p>
      <div className="profiles">
        {process.env.NEXT_PUBLIC_GITHUB_URL && (
          <a
            href={process.env.NEXT_PUBLIC_GITHUB_URL}
            target="_blank"
            rel="noreferrer"
          >
            Ver en GitHub ↗
          </a>
        )}
        {process.env.NEXT_PUBLIC_LINKEDIN_URL && (
          <a
            href={process.env.NEXT_PUBLIC_LINKEDIN_URL}
            target="_blank"
            rel="noreferrer"
          >
            LinkedIn ↗
          </a>
        )}
      </div>
    </>
  );
}

export function Welcome({ enter }: { enter: () => void }) {
  const [section, open] = useState("");
  return (
    <div className="welcome">
      <section className="modal">
        <div className="wordmark">
          <Building2 size={26} /> Madrid Rehab Intelligence
        </div>
        {section ? (
          <>
            <button className="back" onClick={() => open("")}>
              ← Volver a la portada
            </button>
            {section === "about" ? <About /> : <PrivateMenu />}
          </>
        ) : (
          <>
            <div className="eyebrow">
              <MapPinned size={16} /> MAPA PÚBLICO · 6 MUNICIPIOS
            </div>
            <h1>La energía de los edificios de Madrid y su entorno</h1>
            <p>
              Localiza una parcela, consulta su información energética y compara
              la cobertura de los certificados entre municipios.
            </p>
            <button className="explore" onClick={enter}>
              Explorar el mapa <ArrowRight size={18} />
            </button>
            <small>
              Acceso gratuito y sin cuenta. Puedes entrar directamente.
            </small>
            <details>
              <summary>Entrar con correo electrónico (opcional)</summary>
              <p>
                Solo comprobamos el formato en este navegador para dar paso al
                mapa. No guardamos ni enviamos el correo. No verifica tu
                identidad ni concede acceso privado.
              </p>
              <form
                autoComplete="off"
                onSubmit={(event) => {
                  event.preventDefault();
                  event.currentTarget.reset();
                  enter();
                }}
              >
                <label>
                  Correo electrónico
                  <input
                    type="email"
                    required
                    maxLength={254}
                    pattern=".+@.+[.].+"
                  />
                </label>
                <button type="submit">Entrar al mapa</button>
              </form>
            </details>
            <div className="profiles">
              <button onClick={() => open("about")}>Sobre el proyecto</button>
              <button onClick={() => open("private")}>
                <LockKeyhole size={14} /> Área privada
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
