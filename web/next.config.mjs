const api = process.env.NEXT_PUBLIC_API_URL;
if (process.env.MRI_BETA === "1" || process.env.VERCEL === "1") {
  if (
    process.env.VERCEL === "1" &&
    api &&
    /^(localhost|127\.|0\.|\[::1\])/.test(new URL(api).hostname)
  ) {
    throw new Error("La API de Vercel debe ser accesible desde Internet");
  }
  if (
    !api ||
    new URL(api).protocol !== "https:" ||
    new URL(api).origin !== api
  ) {
    throw new Error("La beta requiere NEXT_PUBLIC_API_URL con origen HTTPS");
  }
}

const mailbox = "alexpalomo75@gmail.com";
const configured = process.env.NEXT_PUBLIC_CONTACT_EMAIL?.trim();
if (configured && configured !== mailbox) {
  throw new Error("Confirmar el cambio del correo público antes de publicar");
}
function profile(value, host) {
  if (!value) return "";
  const url = new URL(value);
  if (
    url.protocol !== "https:" ||
    ![host, "www." + host].includes(url.hostname) ||
    url.username ||
    url.password
  )
    throw new Error("Enlace de perfil inválido");
  return url.href;
}

export default {
  env: {
    NEXT_PUBLIC_API_URL: api || "http://127.0.0.1:8000",
    NEXT_PUBLIC_EMAIL_ENTRY:
      process.env.VERCEL === "1"
        ? "1"
        : process.env.NEXT_PUBLIC_EMAIL_ENTRY || "0",
    NEXT_PUBLIC_CONTACT_EMAIL: configured || mailbox,
    NEXT_PUBLIC_GITHUB_URL: profile(
      process.env.NEXT_PUBLIC_GITHUB_URL ??
        "https://github.com/apalomo75/madrid-rehab-intelligence",
      "github.com",
    ),
    NEXT_PUBLIC_LINKEDIN_URL: profile(
      process.env.NEXT_PUBLIC_LINKEDIN_URL,
      "linkedin.com",
    ),
  },
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 2 },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          {
            key: "Content-Security-Policy",
            value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'",
          },
        ],
      },
    ];
  },
};
