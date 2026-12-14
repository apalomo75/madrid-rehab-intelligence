import "leaflet/dist/leaflet.css";
import "./style.css";
export const metadata = {
  title: "Madrid Rehab Intelligence · Atlas documental",
  description:
    "Cartografía parcelaria y cobertura energética de seis municipios de Madrid.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es">
      <body>{children}</body>
    </html>
  );
}
