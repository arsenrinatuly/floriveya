import { build } from 'esbuild';

await build({
  entryPoints: ['app.jsx'],
  bundle: true,
  splitting: true,
  format: 'esm',
  minify: true,
  legalComments: 'linked',
  chunkNames: 'chunks/[name]-[hash]',
  outdir: '../static',
});
