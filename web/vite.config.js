import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  // VITE_API_URL lives in the repo root .env, shared with the API.
  envDir: '..',
  // Relative paths, so the static build works from any folder on any host.
  base: './',
  test: { environment: 'happy-dom' },
})
