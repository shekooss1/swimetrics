# Swimettrics

A frontend-only swim performance analytics web app, built with React, TypeScript, Tailwind CSS, and React Router. All data is mocked — there is no backend, database, API, or real authentication.

## Getting started

```bash
npm install
npm run dev
```

Then open the printed local URL (usually `http://localhost:5173`).

## Build for production

```bash
npm run build
npm run preview
```

## Tech stack

- React 19 + TypeScript
- Vite
- Tailwind CSS v4
- React Router v7
- Recharts (dashboard charts)
- lucide-react (icons)

## Notes

- Login / Sign Up are UI-only — submitting either form flips a local `isAuthenticated` boolean in `App.tsx` and redirects to the dashboard. No credentials are stored or validated.
- All swimmer stats, sessions, pricing, and team content live in `src/data/mockData.ts`. Swap that file out to point the UI at real data later.
- Images use Unsplash URLs as placeholders; the analysis video uses a public MDN sample video as a placeholder.
