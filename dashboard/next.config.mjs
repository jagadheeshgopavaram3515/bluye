/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Dashboard is a kiosk app; no image optimization server needed on the Pi.
  images: { unoptimized: true },
};

export default nextConfig;
