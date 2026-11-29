// Storybook 10: types come from the framework package. Swap to '@storybook/web-components-vite' in the WC lane.
import type { Preview } from '@storybook/react-vite'

// Import the SAME built design tokens the app consumes, so stories and app never diverge.
// `just tokens` (style-dictionary) generates this from src/tokens/.
import '../src/tokens/build/tokens.css'

const preview: Preview = {
  parameters: {
    controls: { matchers: { color: /(background|color)$/i, date: /Date$/i } },
    a11y: { test: 'error' }, // L2+: a11y violations fail the story test. Use 'todo' (report only) at L0/L1.
  },
  // Every component should be exercised in both themes — a "reasonable state" per the rulebook.
  globalTypes: {
    theme: {
      description: 'Design-token theme',
      defaultValue: 'light',
      toolbar: { icon: 'circlehollow', items: ['light', 'dark'] },
    },
  },
}

export default preview
