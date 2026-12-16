Tribal AI Website Studio App.jsx replacement

1. Back up your current src/App.jsx.
2. Replace frontendwebsite_studio/src/App.jsx with the src/App.jsx in this package.
3. Ensure the Vite dev server proxies /api to http://127.0.0.1:8000.
   Example vite.config.js:
   import { defineConfig } from 'vite'
   import react from '@vitejs/plugin-react'
   export default defineConfig({
     plugins: [react()],
     server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } } }
   })
4. Keep your existing App.css and index.css. The replacement uses common existing class names;
   if some controls are unstyled, add styles for .auth-screen, .auth-card, .code-layout,
   .file-list, .code-view, .code-head, .project-library, .project-row, .error, .loading-bar.
5. Run npm.cmd run dev from frontendwebsite_studio.
6. Sign in using the same email/password as your existing Tribal AI account.

Notes:
- JWT is held in sessionStorage for this browser tab only.
- The API calls use the existing /api/v1/auth and /api/v1/website-builder endpoints.
- The Code tab loads project.source_files from GET /projects/{project_id}.
- Preview is deliberately sandboxed and limited; generated code is not executed by the backend.
- If source_files comes back as filenames only, update the backend project detail endpoint to return file contents.
