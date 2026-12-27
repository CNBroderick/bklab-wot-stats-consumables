// Build only. Preserve the two Gameface ES modules and all client property names.
const { transformSync } = require('esbuild')
const fs = require('node:fs')
const source = fs.readFileSync('experiment/' + process.argv[2], 'utf8')
const { code } = transformSync(source, {
  format: 'esm',
  target: 'es2021',
  minify: true,
  charset: 'utf8',
  legalComments: 'none'
})
process.stdout.write(code)
