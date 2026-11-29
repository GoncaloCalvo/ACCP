/** @type {import('tailwindcss').Config} */

// "Red Pencil" design tokens. Colours live as RGB triplets in src/index.css
// (:root) so Tailwind opacity modifiers work, e.g. bg-redpen/15. (Not "red"/"blue":
// that would replace Tailwind's red-*/blue-* scales.)
const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: [
    './index.html',
    './src/**/*.{js,ts,jsx,tsx}',
  ],
  theme: {
    extend: {
      colors: {
        desk: token('desk'),     // page background
        sheet: token('sheet'),   // the manuscript page
        edge: token('edge'),     // sheet border
        stack: token('stack'),   // flat offset "paper stack" behind a sheet
        ink: token('ink'),       // primary text
        ink2: token('ink2'),     // secondary text, labels
        line: token('line'),     // hairline rules
        faint: token('faint'),   // dashed rules, link underlines
        redpen: token('red'),    // red pencil: conflicts
        bluepen: token('blue'),  // blue pencil: fixes, suggestions
        stet: token('stet'),     // dismissed marks
      },
      fontFamily: {
        serif: ['Newsreader', 'Georgia', 'serif'],
        mono: ['"IBM Plex Mono"', 'ui-monospace', 'monospace'],
      },
      keyframes: {
        // A red-pencil stroke being drawn: the "reading" indicator.
        draw: {
          '0%': { transform: 'scaleX(0)' },
          '100%': { transform: 'scaleX(1)' },
        },
      },
      animation: {
        draw: 'draw 1.6s ease-in-out infinite alternate',
      },
      boxShadow: {
        stack: '6px 6px 0 rgb(var(--stack))',
      },
    },
  },
  plugins: [],
}
