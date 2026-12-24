// Runs the website on Vercel. Set API_UPSTREAM there to the API's address on Render.
// The browser only ever talks to the website, which passes /api on, so sign-in works.
const api = process.env.API_UPSTREAM?.replace(/\/+$/, "");
if (!api?.startsWith("https://")) {
  throw new Error("Set API_UPSTREAM to the API's address, starting with https://");
}

export const config = {
  framework: "vite",
  buildCommand: "VITE_API_BASE_URL=/api npm run build",
  rewrites: [
    { source: "/api/:path*", destination: `${api}/api/:path*` },
    { source: "/(.*)", destination: "/index.html" },
  ],
  // The API sets its own headers. These match nginx.conf.template.
  headers: [
    {
      source: "/((?!api/).*)",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "no-referrer" },
        {
          key: "Content-Security-Policy",
          value:
            "default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
        },
      ],
    },
  ],
};
