"use client";
import { useState } from "react";
import { ArrowRight, Building2, MapPinned, LockKeyhole } from "lucide-react";

import tools from "./tools.json";

const contact = process.env.NEXT_PUBLIC_CONTACT_EMAIL!;
export function PrivateMenu() {
  return (
    <>
      <h2>Herramientas de análisis avanzado</h2>
      <p>
        Acceso restringido a usuarios autorizados de Madrid Rehab Intelligence
      </p>
      <p className="contact">
        Para solicitar acceso, contacta con{" "}
        <a href={"mailto:" + contact}>{contact}</a>.
      </p>
      {tools.map(({ id, name, description }) => (
        <details key={id}>
          <summary>{name}</summary>
          <p>
            <strong>Acceso restringido.</strong> Esta herramienta aún no está
            disponible.
          </p>
          <p>{description}</p>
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
            <small>Acceso gratuito, sin cuenta ni registro.</small>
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
