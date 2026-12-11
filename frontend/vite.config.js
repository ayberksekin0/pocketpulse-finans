import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Geliştirme: `npm run dev` → http://localhost:5173 (API istekleri 8001'deki backend'e yönlendirilir)
// Yayın:      `npm run build` → frontend/dist (backend bu klasörü http://127.0.0.1:8001 adresinden sunar)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8001', changeOrigin: true },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 900,
  },
});
