# KhmerDub Studio Frontend

React application for KhmerDub Studio, built with Vite, TypeScript (strict
mode), Tailwind CSS, shadcn/ui, and React Router.

Architecture and structure follow the Engineering Handbook:

- `docs/engineering/03-project-structure.md` — folder layout
- `docs/engineering/06-frontend-architecture.md` — frontend architecture
- `docs/engineering/04-coding-standards.md` — coding standards

## Structure

```text
src/
├── app/          # Application root, router, navigation config
├── pages/        # Route-level pages (lazy-loaded)
├── components/   # Presentational components (layout/, ui/)
├── features/     # Feature modules (populated in later phases)
├── hooks/        # Shared hooks
├── services/     # Service layer (populated in later phases)
├── store/        # Application state (populated in later phases)
├── styles/       # Global styles and design tokens
├── types/        # Shared TypeScript types
└── utils/        # Framework-agnostic utilities
```

## Commands

```bash
npm install      # install dependencies
npm run dev      # start the Vite dev server
npm run build    # type-check and build for production
npm run lint     # run oxlint
npm run preview  # preview the production build
```

shadcn/ui components are added with `npx shadcn@latest add <component>` and
generated into `src/components/ui/` (see `components.json`).
