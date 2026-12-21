import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const port = Number(process.env.FRONTEND_PORT ?? 3000)
if (!Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('FRONTEND_PORT must be an integer from 1 to 65535')
}

export default defineConfig({
  plugins: [react()],
  server: { port, strictPort: true },
  define: {
    'import.meta.env.API_URL': JSON.stringify(process.env.API_URL ?? 'http://localhost:8000'),
  },
})
