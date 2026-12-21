/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// base './' + hash routing keeps the bundle path-agnostic: it is served by FastAPI at /cryoroute/.
export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss()],
  server: { port: 5174, proxy: { '/api': { target: 'http://127.0.0.1:8513', rewrite: (p) => '/cryoroute' + p } } },
  build: { outDir: 'dist', chunkSizeWarningLimit: 1500 },
  test: { environment: 'jsdom', setupFiles: ['./src/test/setup.ts'], include: ['src/**/*.test.{ts,tsx}'], css: false },
})
