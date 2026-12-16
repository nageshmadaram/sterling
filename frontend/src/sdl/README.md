# Sterling Design Language

SDL is the shared source for application design tokens and reusable interface
primitives. Add a token to `tokens.ts` and regenerate `tokens.css` with
`npm run sdl:tokens`; never hand-edit the generated stylesheet.
Color roles are defined for light, dark, and elevated-grey themes, and
components should read those semantic roles rather than choose colors directly.
The current React/TypeScript stack, TanStack Query for server state, and
Lightweight Charts for market data already cover the shared UI needs; add a
dependency only when profiling or a concrete capability gap justifies it.

Import primitives from `src/sdl/components`. Use `PageHeader`, `Text`, `Grid`,
`DataTable`, `ChartFrame`, `Skeleton`, `EmptyState`, `Tooltip`, `Button`,
`Field`/`SelectField`/`TextAreaField`/`SuggestionField`, `Dialog`/`Drawer`, and `PopoverSurface`
before introducing a local visual pattern. `PopoverSurface` provides
presentation only: its owner must control visibility, keyboard dismissal, and
the correct ARIA role. `SuggestionField` uses the browser's native `datalist`
behavior instead of introducing a custom autocomplete dependency.

Compose pages from domain components, keeping data fetching and trading
behavior in their existing owners. Use semantic color tokens for status and
market meaning; keep chart rendering and domain-specific table interactions
with their specialized components. Add a shared primitive only when it has a
stable API and can serve more than one surface.
