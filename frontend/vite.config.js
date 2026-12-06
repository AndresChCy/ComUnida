import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// Dirección de la API a la que el servidor de desarrollo reenvía /api.
//  - Fuera de Docker: la API en tu máquina (http://localhost:8000).
//  - En Docker Compose: el contenedor `api` (ver docker-compose.yml en la raíz).
const apiTarget = process.env.VITE_PROXY_TARGET ?? 'http://localhost:8000';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Docker en Windows/macOS no siempre notifica cambios en archivos montados.
    watch: { usePolling: process.env.CHOKIDAR_USEPOLLING === 'true' },
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
    },
  },
});
