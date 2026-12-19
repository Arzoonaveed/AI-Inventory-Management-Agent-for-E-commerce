import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// During `npm run dev` the React app lives on :5173 while FastAPI serves the
// data on :8000. Proxying /api keeps the UI code identical in dev and in the
// production build (where FastAPI serves the built files itself).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: process.env.VITE_API_TARGET || 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: true,
  },
});
