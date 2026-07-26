import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxy API + WebSocket to the backend so the dashboard uses same-origin
// relative URLs in dev (no CORS juggling).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://localhost:8000', changeOrigin: true },
      '/ws': { target: 'ws://localhost:8000', ws: true },
    },
  },
})
