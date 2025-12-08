// vite.config.js
import { defineConfig } from 'vite'
// @ts-ignore ???
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  root: './',
  build: {
    outDir: '../static',
    rollupOptions: {
      input: {
        main: 'src/main.ts',
        settings: 'src/settings.ts',
        styles: 'src/style.css',
        // добавьте другие entrypoints при необходимости
      }
    },
    manifest: true,
  },
  server: {
    port: 5173,
    strictPort: true,
    // если нужно — прокси API-запросов в FastAPI
    // proxy: {
    //   '/api': 'http://127.0.0.1:8000'
    // }
  },
  plugins: [
      tailwindcss(),
  ]
})