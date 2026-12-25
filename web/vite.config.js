import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const read = (path) => readFileSync(resolve(import.meta.dirname, path), 'utf8')

/** Writes sw.js, which keeps the files of this build on the phone. A new build gives it a new version. */
const keepApp = {
  name: 'keep-app',
  apply: 'build',
  enforce: 'post',
  generateBundle(_, bundle) {
    const files = ['./', 'icon.svg', 'manifest.webmanifest', ...Object.keys(bundle).filter((file) => file.startsWith('assets/'))]
    const worker = read('src/sw.js')
    const content = [worker, ...files, read('index.html'), read('public/icon.svg'), read('public/manifest.webmanifest')]
    const version = createHash('sha256').update(content.join('\n')).digest('hex').slice(0, 12)
    const source = `const VERSION = '${version}'\nconst FILES = ${JSON.stringify(files)}\n${worker}`
    this.emitFile({ type: 'asset', fileName: 'sw.js', source })
  },
}

export default defineConfig({
  plugins: [react(), keepApp],
  // VITE_API_URL lives in the repo root .env, shared with the API.
  envDir: '..',
  // Relative paths, so the static build works from any folder on any host.
  base: './',
  test: { environment: 'happy-dom' },
})
