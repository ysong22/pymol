import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Backend API port (see aavviewer/dev-backend.sh). Overridable via env.
const API_PORT = process.env.AAV_API_PORT ?? '8010'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': {
        target: `http://localhost:${API_PORT}`,
        changeOrigin: true,
      },
    },
  },
})
