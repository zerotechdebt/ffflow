import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { storybookTest } from '@storybook/addon-vitest/vitest-plugin'
import react from '@vitejs/plugin-react' // react lane only; delete in the web-components lane
import { playwright } from '@vitest/browser-playwright'
import { defineConfig } from 'vitest/config'

const dirname = path.dirname(fileURLToPath(import.meta.url))

// Real-DOM browser runs, shared by the component tests and the story tests.
const browser = {
  enabled: true,
  headless: true,
  provider: playwright(),
  instances: [{ browser: 'chromium' as const }],
}

// UI projects run THREE test projects, selected by name (never by path):
//  - unit:      non-UI logic (mirrors the base typescript cartridge)
//  - browser:   component tests in a real DOM (truer than jsdom for layout/interaction)
//  - storybook: every story renders and its play() function runs, via @storybook/addon-vitest
// `just test` / `just coverage` run unit + browser; `just test-stories` runs storybook.
export default defineConfig({
  test: {
    projects: [
      {
        test: {
          name: 'unit',
          include: ['tests/**/*.test.ts'],
          environment: 'node',
        },
      },
      {
        plugins: [react()],
        test: {
          name: 'browser',
          include: ['src/components/**/*.test.{ts,tsx}'],
          // Registers jest-dom matchers and unmounts between tests (written from vitest.setup.ts.<lane>).
          setupFiles: ['./vitest.setup.ts'],
          browser,
        },
      },
      {
        plugins: [storybookTest({ configDir: path.join(dirname, '.storybook') })],
        test: {
          name: 'storybook',
          browser,
        },
      },
    ],
    coverage: {
      provider: 'v8',
      include: ['src/components/**'],
      thresholds: { lines: 95, functions: 95, branches: 90, statements: 95 },
    },
  },
})
