# Democracy Sausage public site

## Running against published data (local dev)

Once part B is done, the site reads its data from same-origin `/data/...` files that Django publishes (doc 15 §4.1-4.2), and sends writes to `VITE_API_BASE_URL` (Django; `backend.` in staging and production, round 148).

In the dev compose stack:

1. Django's publisher writes to the **local sink** folder, and the dev nginx container `data_nginx` serves that folder at `/data/` with production-like headers, including `Content-Encoding: br` (A14).
2. Load the committed small synthetic fixture (A21) into a fresh database, then publish it into the sink with `republish_all --force` (A14).
3. Start the `frontend_public_redesign` container. Vite proxies `/data` to `http://data_nginx` (`vite.config.ts`), a name that only resolves inside the compose network; running `pnpm start` on the host, point that proxy at wherever you serve the files. Deep links are served by Vite.

Before A14 and A21 land, there's no sink to publish into. The hand-written fixtures in `src/test-fixtures/data/` have the published layout, so any static server pointed at `src/test-fixtures/` at `data_nginx`'s address works in its place.

`src/test-fixtures/` holds the files the unit tests load. They're hand-written to match doc 15 §4.1 until A15 merges; then they're replaced with A15's golden files (round 127).

Checks: `pnpm biome check`, `pnpm tsc --noEmit`, `pnpm test` and `pnpm build`.

## React + TypeScript + Vite

This template provides a minimal setup to get React working in Vite with HMR and some ESLint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react/README.md) uses [Babel](https://babeljs.io/) for Fast Refresh
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react-swc) uses [SWC](https://swc.rs/) for Fast Refresh

## TypeScript module resolution

The [TypeScript configuration](./tsconfig.json) uses `moduleResolution: "bundler"`
with `module: "ESNext"` to match Vite's module resolution and avoid the deprecated
`node` (`node10`) resolution mode.

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type aware lint rules:

- Configure the top-level `parserOptions` property like this:

```js
   parserOptions: {
    ecmaVersion: 'latest',
    sourceType: 'module',
    project: ['./tsconfig.json', './tsconfig.node.json'],
    tsconfigRootDir: __dirname,
   },
```

- Replace `plugin:@typescript-eslint/recommended` to `plugin:@typescript-eslint/recommended-type-checked` or `plugin:@typescript-eslint/strict-type-checked`
- Optionally add `plugin:@typescript-eslint/stylistic-type-checked`
- Install [eslint-plugin-react](https://github.com/jsx-eslint/eslint-plugin-react) and add `plugin:react/recommended` & `plugin:react/jsx-runtime` to the `extends` list
