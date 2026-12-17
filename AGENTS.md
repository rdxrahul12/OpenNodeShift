# AGENTS.md — OpenNodeShift project rules

These rules apply to every agent session, prompt and code change in this repository.

## 1. Project identity and clean-room rules (non-negotiable)

- The project name is **OpenNodeShift**. Never use `NodeShift` as our name, logo,
  product title or branding. Comparison text in docs is the only allowed mention.
- Clean-room: study public behaviour only. Never copy NodeShift code, copy, assets,
  colours, UI or binaries. Spec first, code second.
- Licence is AGPL-3.0. Keep the licence header on new source files.
- The backend MVP is Python 3.12 standard library first (`services/detect`,
  `services/guardrails`, `services/gateway`, `deploy/compose`). Do not move product
  logic out of Python without being asked. The React studio is the UI layer only.
- Honesty: unbuilt features stay marked **Planned** in README. Never fake demos,
  screenshots or test results.
- Do not write raw PII to logs, audit rows, exports or errors. Fail closed.

## 2. UI library stack (2026)

Use this stack for every UI change. Install with `npx shadcn@latest add <item>` or
npm. Do not invent parallel alternatives.

### Node graph and auto-layout
- **`@xyflow/react`** (React Flow): infinite canvas, custom node wrappers,
  bezier/step edges, mini-map, controls.
- **`elkjs`**: algorithmic auto-layout (`layered` direction RIGHT) behind a
  one-click "Auto layout" action.

### Primitives and icons
- **shadcn/ui** with **Base UI** primitives (`@base-ui/react`; the old
  `@base-ui-components/react` package is deprecated) and
  **Tailwind CSS v4** (`tailwindcss`, `@tailwindcss/vite`). Use for toolbars,
  inspector drawers, modals, context menus, `cmdk` command palettes.
- **`lucide-react`** and **Hugeicons** (`@hugeicons/react`) for 1.5px stroke icons:
  node headers, ports, toolbars.

### Motion and feedback
- **`motion`** (`motion/react`) and Animate UI patterns for animated tabs, sliding
  segmented controls, collapsible inspector accordions, spring drawers.
- **`@number-flow/react`** for zoom %, token counters, latency timers, node metrics.
- **`sonner`** for toasts: workflow saved, JSON exported, execution errors.

### AI-native execution components
- Vercel AI Elements and Beautiful UI patterns for streaming text previews,
  "thinking" indicators, tool-call chips, JSON diff viewers, approval cards.
  Build them as our own components under `components/ui` or `components/workflow`.

### Canvas polish
- React Bits patterns for subtle dot/grid canvas backgrounds and spotlight cards.
- Magic UI `BorderBeam` on selected/executing nodes, `AnimatedBeam` for live data
  flow, `BentoGrid` for template galleries.
- Prefer copy-paste registry components (shadcn compatible) over locked-in
  black-box UI libraries. All UI component code lives in `components/ui`.

## 3. Design and code enforcement

- No generic "AI-generated" look. No purple-blue gradients. No heavy drop shadows.
  No plain unstyled Tailwind boxes. Target: tactile, engineered, high-craft
  (Linear, Raycast, n8n level).
- Borders: crisp `1px` hairlines (`border-zinc-800`).
- Surface elevation: `bg-zinc-950` → `bg-zinc-900` → `bg-zinc-800/50`.
- Numbers, IDs, port types, JSON payloads: `tabular-nums` and monospace
  (`Geist Mono` or `JetBrains Mono`).
- Springs: `stiffness: 400, damping: 30` (no linear-heavy gimmicks).
- Keep node shells, port handles, inspector forms and execution logs decoupled and
  strongly typed in TypeScript. No `any` in exported component props.
- All UI strings are English. The project is English-only for now.
- UI workspace: `apps/studio` (Vite + React + TypeScript), built to static files
  that the Python gateway can serve later. The old page in `apps/web` stays until
  the studio replaces it.

## 4. Checks

- Backend: `python -m unittest discover -s tests`
- Studio: `cd apps/studio && npm run build` (runs `tsc -b` and Vite build)
