// Separate test-only build. Never an input to the production Vite build.
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'
export default defineConfig({ plugins: [vue()], build: { outDir: 'dist-monitoring-preview', rollupOptions: { input: fileURLToPath(new URL('./monitoring-preview.html', import.meta.url)) } } })
