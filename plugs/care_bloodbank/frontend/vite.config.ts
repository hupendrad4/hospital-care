import { cpSync } from "node:fs";
import path from "node:path";

import federation from "@originjs/vite-plugin-federation";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { build } from "rolldown";
import { defineConfig, esmExternalRequirePlugin } from "vite";

export default defineConfig({
  plugins: [
    tailwindcss(),
    react(),
    {
      name: "care-bloodbank-assets",
      writeBundle({ dir }) {
        if (!dir) return;
        for (const name of ["LICENSE", "NOTICE", "CARE-UI-LICENSE"])
          cpSync(name, path.join(dir, name));
        cpSync("src/locale", path.join(dir, "locale"), { recursive: true });
      },
    },
    {
      // From care_imaging (MIT). Base UI imports two CommonJS shims that would
      // bring a second React; make them one ESM module that uses CARE's React.
      name: "care-react-store",
      enforce: "pre",
      resolveId(id) {
        if (/^use-sync-external-store\/shim(?:\/with-selector)?$/.test(id))
          return "\0care-react-store";
      },
      async load(id) {
        if (id !== "\0care-react-store") return;
        const result = await build({
          input: path.resolve(
            import.meta.dirname,
            "scripts/external-store.mjs",
          ),
          platform: "browser",
          write: false,
          plugins: [esmExternalRequirePlugin({ external: ["react"] })],
          transform: { define: { "process.env.NODE_ENV": '"production"' } },
        });
        return result.output[0].code;
      },
    },
    federation({
      name: "care_bloodbank_fe",
      filename: "remoteEntry.js",
      exposes: { "./manifest": "./src/manifest.tsx" },
      shared: [
        "react",
        "react-dom",
        "react-i18next",
        "@tanstack/react-query",
        "@tanstack/react-router",
        "sonner",
      ],
    }),
  ],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  // The federation plugin cannot resolve its CSS references in minified code.
  build: { target: "es2022", minify: false, cssCodeSplit: false },
  preview: { port: 4189, host: "127.0.0.1", strictPort: true, cors: true },
});
