const api = process.env.NEXT_PUBLIC_API_URL;
if (process.env.MRI_BETA === "1" || process.env.VERCEL === "1") {
  if (process.env.VERCEL === "1" && api && /^(localhost|127\.|0\.|\[::1\])/.test(new URL(api).hostname)) {
    throw new Error("La API de Vercel debe ser accesible desde Internet");
  }
  if (!api || new URL(api).protocol !== "https:" || new URL(api).origin !== api) {
    throw new Error("La beta requiere NEXT_PUBLIC_API_URL con origen HTTPS");
  }
}

export default {
  env: { NEXT_PUBLIC_API_URL: api || "http://127.0.0.1:8000" },
  poweredByHeader: false,
  devIndicators: false,
  experimental: { cpus: 2 },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Content-Security-Policy", value: "frame-ancestors 'none'; object-src 'none'; base-uri 'self'" },
      ],
    }];
  },
};
