/** @type {import("next").NextConfig} */
const config = {
  turbopack: { root: import.meta.dirname },
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${process.env.UNDERSTOOD_API_ORIGIN ?? "http://127.0.0.1:8000"}/api/v1/:path*`,
      },
    ];
  },
};

export default config;
