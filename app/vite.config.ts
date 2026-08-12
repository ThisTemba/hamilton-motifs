import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  // GitHub Pages serves a project site from /<repo>/, not from the domain root,
  // so assets are addressed relative to the page. That keeps the build working
  // at any depth without this file knowing the repository name. Set BASE_PATH
  // to an absolute prefix if you ever need one (a custom domain, say).
  base: process.env.BASE_PATH ?? './',
  plugins: [react()],
})
