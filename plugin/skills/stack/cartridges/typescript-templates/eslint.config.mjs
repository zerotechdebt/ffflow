import js from '@eslint/js'
import { defineConfig } from 'eslint/config'
import tseslint from 'typescript-eslint'

export default defineConfig(
  { ignores: ['dist/', 'coverage/', 'reports/', 'storybook-static/'] },
  js.configs.recommended,
  tseslint.configs.recommended,
  {
    rules: {
      // complexity_limit from the stack cartridge. ESLint has no CLI flag for this;
      // the limit lives here so `just lint`, `just lint-check` and editors all enforce it.
      complexity: ['error', 10],
    },
  },
)
