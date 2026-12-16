/** @type {import('next').NextConfig} */
const config = {
  // P02 uploads pass through a same-origin Server Action (BFF); the API enforces its own 5 MB limit.
  experimental: { serverActions: { bodySizeLimit: "6mb" } },
};

export default config;
