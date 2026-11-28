import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Boundary of the assistant module (features/assistant): it must stay
  // reusable by another app. It imports itself and shared primitives only; all
  // the business goes through AssistantConfig.
  {
    files: ["features/assistant/**/*.{ts,tsx}"],
    rules: {
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              regex: "^@/(?!features/assistant(/|$)|components/ui/|lib/api-fetch$|lib/utils$)",
              message:
                "Reusable assistant module: import itself and shared primitives only (components/ui, api-fetch, utils). Business goes through AssistantConfig.",
            },
          ],
        },
      ],
    },
  },
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts"]),
]);

export default eslintConfig;
