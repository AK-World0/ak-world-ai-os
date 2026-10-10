import { defineConfig } from "vite";
import { resolve } from "node:path";

export default defineConfig({
  root: resolve(__dirname, "src/renderer"),
  base: "./",
  assetsInclude: ["**/*.vrm", "**/*.glb"],
  build: {
    outDir: resolve(__dirname, "dist-renderer"),
    emptyOutDir: true,
    sourcemap: false,
    // Worklet modules must be same-origin files; data URLs violate renderer CSP.
    assetsInlineLimit: 0,
    rollupOptions: {
      input: {
        dashboard: resolve(__dirname, "src/renderer/index.html"),
        avatar: resolve(__dirname, "src/renderer/avatar.html"),
      },
    },
  },
});

