// SPDX-License-Identifier: GPL-3.0-only
//
// Build the tank demo payload with the real OpenPLC Editor, headless.
//
// Starts the extracted Editor AppImage with a DevTools port and drives its window with Playwright over
// CDP (the packaged app disables Node's inspector, so Playwright's Electron launcher cannot attach),
// following the Editor's own end-to-end tests (open the project from the start screen, Build options →
// "Build only"), then copies `build/OpenPLC Runtime v4/src` into the repository.
//
// Run through scripts/editor-build.sh (it sets the paths and wraps this in xvfb-run).
// Inputs (environment):
//   EDITOR_BIN      path to the extracted Editor executable (squashfs-root/open-plc-editor)
//   PLAYWRIGHT_DIR  folder that holds node_modules/playwright-core
//   PROJECT_SRC     Editor project folder to build (demo/tank/editor/tank-st)
//   PAYLOAD_OUT     where the generated sources are copied (scripts/payload.py packs them)
//   WORK_DIR        scratch folder (project copy, Editor user data, screenshots)
//   BUILD_TIMEOUT_S optional, seconds to wait for the build to finish (default 240)

import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import { join } from 'node:path'

const need = (name) => {
  const value = process.env[name]
  if (!value) {
    console.error(`editor-build: ${name} is not set`)
    process.exit(2)
  }
  return value
}

const editorBin = need('EDITOR_BIN')
const playwrightDir = need('PLAYWRIGHT_DIR')
const projectSrc = need('PROJECT_SRC')
const payloadOut = need('PAYLOAD_OUT')
const workDir = need('WORK_DIR')
const buildTimeoutMs = Number(process.env.BUILD_TIMEOUT_S || '240') * 1000

const { chromium } = createRequire(join(playwrightDir, 'package.json'))('playwright-core')

// Messages the Editor prints in its Console tab (openplc-editor e2e/build-st-program-features.spec.ts).
const BUILD_DONE = 'Compile only mode — skipping upload to runtime.'
const BUILD_STOPPED = 'Stopping compilation process.'
const TARGET_DIR = join('build', 'OpenPLC Runtime v4', 'src')

const projectName = JSON.parse(readFileSync(join(projectSrc, 'project.json'), 'utf-8')).meta.name

rmSync(workDir, { recursive: true, force: true })
const project = join(workDir, 'project')
const userData = join(workDir, 'userdata')
cpSync(projectSrc, project, { recursive: true })

// Recent-projects list so the start screen shows the project (same as the Editor's e2e helpers).
const history = join(userData, 'User', 'History')
mkdirSync(history, { recursive: true })
const now = new Date().toISOString()
writeFileSync(
  join(history, 'projects.json'),
  JSON.stringify([
    { name: projectName, path: project, projectFilePath: join(project, 'project.json'), createdAt: now, lastOpenedAt: now },
  ]),
)
writeFileSync(join(history, 'libraries.json'), '[]')
const runtimeDir = join(userData, 'User', 'Runtime')
mkdirSync(runtimeDir, { recursive: true })
writeFileSync(join(runtimeDir, 'arduino-core-control.json'), '[]')
writeFileSync(join(runtimeDir, 'arduino-library-control.json'), '[]')

// Port 0: Chromium picks a free port and writes it to <user-data-dir>/DevToolsActivePort.
const child = spawn(editorBin, ['--no-sandbox', `--user-data-dir=${userData}`, '--remote-debugging-port=0'], {
  env: { ...process.env, NODE_ENV: 'production' },
  stdio: ['ignore', 'ignore', 'ignore'],
})
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

let status = 1
let page
let browser
try {
  const portFile = join(userData, 'DevToolsActivePort')
  let deadline = Date.now() + 90000
  while (!existsSync(portFile) && Date.now() < deadline) await sleep(500)
  if (!existsSync(portFile)) throw new Error('the Editor did not open a DevTools port')
  const port = readFileSync(portFile, 'utf-8').split('\n')[0].trim()
  browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)

  // The app opens a splash window first; pick the real one by URL.
  deadline = Date.now() + 90000
  while (!page && Date.now() < deadline) {
    for (const context of browser.contexts()) {
      for (const w of context.pages()) {
        if (w.url().includes('index.html')) page = w
      }
    }
    if (!page) await sleep(500)
  }
  if (!page) throw new Error('main window never appeared')
  // Under Xvfb the window opens at 800x573, which the Editor treats as a phone and refuses.
  await page.setViewportSize({ width: 1500, height: 950 })
  await page.waitForLoadState('domcontentloaded')

  await page.getByText(projectName, { exact: true }).first().click({ timeout: 60000 })
  await page.getByRole('button', { name: 'Build options' }).click({ timeout: 60000 })
  await page.getByText('Build only', { exact: true }).click({ timeout: 15000 })

  const consoleTab = page.getByRole('tabpanel', { name: 'Console' })
  // Wait for whichever comes first: the build finished, or the Editor stopped it (a compile error).
  const done = consoleTab.getByText(BUILD_DONE).first()
  await done.or(consoleTab.getByText(BUILD_STOPPED).first()).waitFor({ state: 'visible', timeout: buildTimeoutMs })
  const log = await consoleTab.innerText().catch(() => '')
  writeFileSync(join(workDir, 'editor-console.txt'), log)
  await page.screenshot({ path: join(workDir, 'editor-build.png') }).catch(() => undefined)
  if (!(await done.isVisible())) throw new Error('the Editor stopped the build (see editor-console.txt)')

  const generated = join(project, TARGET_DIR)
  if (!existsSync(join(generated, 'generated.hpp'))) throw new Error(`no generated.hpp in ${generated}`)
  rmSync(payloadOut, { recursive: true, force: true })
  cpSync(generated, payloadOut, { recursive: true })
  console.log(`editor-build: payload written to ${payloadOut}`)
  // xvfb-run's own exit status is not reliable on every host; the shell wrapper checks this file.
  writeFileSync(join(workDir, 'build-ok'), `${new Date().toISOString()}\n`)
  status = 0
} catch (error) {
  console.error(`editor-build: ${error instanceof Error ? error.message : String(error)}`)
  if (page) {
    await page.screenshot({ path: join(workDir, 'editor-failure.png') }).catch(() => undefined)
    const text = await page.locator('body').innerText().catch(() => '')
    writeFileSync(join(workDir, 'editor-failure.txt'), text)
  }
} finally {
  await browser?.close().catch(() => undefined)
  child.kill('SIGTERM')
  await sleep(3000)
  if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
}
process.exit(status)
