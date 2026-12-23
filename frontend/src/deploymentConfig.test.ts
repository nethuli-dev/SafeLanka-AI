import { describe, expect, it } from 'vitest'

import packageJsonText from '../package.json?raw'
import vercelJsonText from '../vercel.json?raw'

describe('Vercel configuration (frontend/vercel.json)', () => {
  const vercel = JSON.parse(vercelJsonText) as { rewrites?: { source: string; destination: string }[] }

  it('sends every path that is not a built file to index.html (browser-history routes)', () => {
    // Vercel serves files that exist in dist/ (index.html, /assets/*, favicon.svg)
    // before applying rewrites, so only routes such as /search reach this rule.
    expect(vercel.rewrites).toEqual([{ source: '/(.*)', destination: '/index.html' }])
  })

  it('contains nothing else (no redirects, headers or environment values)', () => {
    expect(Object.keys(vercel)).toEqual(['rewrites'])
  })
})

describe('Node.js version (frontend/package.json engines)', () => {
  const pkg = JSON.parse(packageJsonText) as { engines?: { node?: string } }

  it('matches what every installed tool supports (react-router needs 22.22+; Vitest supports 22 and 24)', () => {
    expect(pkg.engines).toEqual({ node: '^22.22.0 || ^24.0.0' })
  })
})

describe('production API URL check in vite.config.ts', () => {
  type CheckPlugin = { name: string; apply?: string; configResolved: (config: unknown) => void }

  async function checkPlugin(): Promise<CheckPlugin> {
    const { default: viteConfig } = await import('../vite.config.ts')
    // Plugin factories may return nested arrays (e.g. @vitejs/plugin-react).
    const plugins = ((viteConfig.plugins ?? []) as unknown[]).flat(3) as CheckPlugin[]
    const plugin = plugins.find((candidate) => candidate?.name === 'safelanka:require-production-api-url')
    if (!plugin) throw new Error('the production API URL check is not registered in vite.config.ts')
    return plugin
  }

  it('is registered for builds only', async () => {
    expect((await checkPlugin()).apply).toBe('build')
  })

  it('fails a production build without a valid HTTPS URL', async () => {
    const plugin = await checkPlugin()
    expect(() => plugin.configResolved({ mode: 'production', env: {} })).toThrow(/VITE_API_BASE_URL is not set/)
    expect(() =>
      plugin.configResolved({ mode: 'production', env: { VITE_API_BASE_URL: 'http://127.0.0.1:8000' } }),
    ).toThrow(/must use https/)
    expect(() =>
      plugin.configResolved({ mode: 'production', env: { VITE_API_BASE_URL: 'https://api.example.com' } }),
    ).not.toThrow()
  })

  it('leaves other modes (local-preview, development) on the local fallback', async () => {
    const plugin = await checkPlugin()
    expect(() => plugin.configResolved({ mode: 'local-preview', env: {} })).not.toThrow()
    expect(() => plugin.configResolved({ mode: 'development', env: {} })).not.toThrow()
  })
})
