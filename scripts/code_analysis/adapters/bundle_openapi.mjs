import { lstat, readFile, realpath, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import $RefParser from '@apidevtools/json-schema-ref-parser'

const [source, input, output] = process.argv.slice(2)
const root = await realpath(source)
const visited = new Map()
let bytes = 0

function insideSource(candidate) {
  const relative = path.relative(root, candidate)
  return relative && relative !== '..' && !relative.startsWith(`..${path.sep}`) &&
    !path.isAbsolute(relative) && !relative.toLowerCase().split(path.sep).includes('.git')
}

const bundle = await $RefParser.bundle(input, {
  parse: { text: false, binary: false },
  resolve: {
    file: false,
    http: false,
    checkout: {
      canRead: true,
      async read(file) {
        const url = file.url
        if (/^[a-z][a-z0-9+.-]*:/i.test(url) && !url.startsWith('file:') && !path.isAbsolute(url)) {
          throw new Error('OpenAPI reference requires a non-local resolver')
        }
        const candidate = path.resolve(url.startsWith('file:') ? fileURLToPath(url) : decodeURIComponent(url))
        if (!insideSource(candidate) || !/\.(?:json|ya?ml)$/i.test(candidate)) {
          throw new Error('OpenAPI reference must point to a JSON or YAML file in the selected checkout')
        }
        const resolved = await realpath(candidate)
        if (!insideSource(resolved)) throw new Error('OpenAPI reference escapes the selected checkout')
        if (visited.has(resolved)) return visited.get(resolved)
        if (visited.size >= 128) throw new Error('OpenAPI reference graph exceeds its file limit')
        const content = (async () => {
          const info = await lstat(resolved)
          bytes += info.size
          if (!info.isFile() || bytes > 20_000_000) {
            throw new Error('OpenAPI reference graph exceeds its input limits')
          }
          return readFile(resolved)
        })()
        visited.set(resolved, content)
        return content
      },
    },
  },
})

const serialized = JSON.stringify(bundle)
if (Buffer.byteLength(serialized) > 20_000_000) throw new Error('Bundled OpenAPI output exceeds its limit')
await writeFile(output, serialized)
process.stdout.write(JSON.stringify({ files: visited.size }))
