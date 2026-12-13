import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // GitHub Pages project sites serve from /<repo>/ — the deploy workflow
  // sets VITE_BASE accordingly. Local dev/build default to '/'.
  base: process.env.VITE_BASE || '/',
})
