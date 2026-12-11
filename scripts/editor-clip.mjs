// SPDX-License-Identifier: GPL-3.0-only
//
// Record the OpenPLC Editor clip: the real Editor uploads the tank program to the real runtime on QNX.
//
// Same start-up as scripts/editor-build.mjs (extracted AppImage, DevTools port, Playwright over CDP;
// selectors follow the Editor's own e2e tests at v4.3.5). Playwright cannot record a window it reaches
// over CDP, so the screen is recorded with `ffmpeg -f x11grab` on the Xvfb display, one segment per run
// of recorded steps. A step with record=false (the login, long waits) runs between segments, so the
// password is never on a recorded frame.
//
// What happens is data: demo/tank/video/editor-steps.json (mode a or b, the steps, holds, timeouts).
// Run through scripts/editor-clip.sh (it opens the tunnel, wraps this in xvfb-run and writes the log).
// Inputs (environment):
//   EDITOR_BIN, PLAYWRIGHT_DIR, PROJECT_SRC, WORK_DIR  as in editor-build.mjs (WORK_DIR outside HOME: the
//                  Editor's Console prints the project folder on screen)
//   STEPS_FILE     the steps file
//   RUNTIME_IP     address typed into the Editor's device screen (the runtime port is fixed at 8443)
//   RUNTIME_ADMIN  JSON file {"user", "password"} of the runtime user (outside the repository; never logged)
//   SEG_DIR        where the recorded segments go (seg-01.webm, seg-02.webm, …)
//   REPO           repository root (mode b uploads with scripts/rtclient.py)
// Output: WORK_DIR/steps.tsv, one line per step: id, PASS|FAIL, action, rec|norec, segment, note.
// The note never carries a typed value.

import { appendFileSync, cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { spawn, spawnSync } from 'node:child_process'
import { createRequire } from 'node:module'
import { join } from 'node:path'

const need = (name) => {
  const value = process.env[name]
  if (!value) {
    console.error(`editor-clip: ${name} is not set`)
    process.exit(2)
  }
  return value
}

const steps = JSON.parse(readFileSync(need('STEPS_FILE'), 'utf-8'))
const editorBin = need('EDITOR_BIN')
const playwrightDir = need('PLAYWRIGHT_DIR')
const projectSrc = need('PROJECT_SRC')
const workDir = need('WORK_DIR')
const runtimeIp = need('RUNTIME_IP')
const adminFile = need('RUNTIME_ADMIN')
const segDir = need('SEG_DIR')
const repo = need('REPO')

const { chromium } = createRequire(join(playwrightDir, 'package.json'))('playwright-core')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const projectName = JSON.parse(readFileSync(join(projectSrc, 'project.json'), 'utf-8')).meta.name
const fillIn = (text) => String(text).replaceAll('{project}', projectName).replaceAll('{runtime_ip}', runtimeIp)
const seconds = (step) => 1000 * (steps.timeouts_s[step.timeout || 'step'] ?? steps.timeouts_s.step)

// ---- screen recorder: one ffmpeg per segment, stopped with "q" so the file is finalised ----
let recorder
let segment = 0
function startSegment() {
  if (recorder) return
  segment += 1
  const { width, height, fps } = steps.screen
  const out = join(segDir, `seg-${String(segment).padStart(2, '0')}.webm`)
  recorder = spawn(
    'nice',
    ['-n', '10', 'ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'x11grab', '-draw_mouse', '1',
      '-video_size', `${width}x${height}`, '-framerate', String(fps), '-i', process.env.DISPLAY,
      '-c:v', 'libvpx', '-deadline', 'realtime', '-cpu-used', '8', '-b:v', '4M', out],
    { stdio: ['pipe', 'ignore', 'inherit'] },
  )
}
async function stopSegment() {
  if (!recorder) return
  const r = recorder
  recorder = undefined
  const ended = new Promise((resolve) => r.once('exit', resolve))
  r.stdin.end('q')
  const done = await Promise.race([ended.then(() => true), sleep(15000).then(() => false)])
  if (!done) r.kill('SIGKILL')
}

// Python (ctypes + libX11): move and resize every top-level window wider than 300 px to 0,0 WxH.
const X11_FILL = [
  'import ctypes, ctypes.util, sys',
  'x = ctypes.CDLL(ctypes.util.find_library("X11"))',
  'x.XOpenDisplay.restype = ctypes.c_void_p',
  'x.XDefaultRootWindow.restype = ctypes.c_ulong',
  'x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]',
  'x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 4',
  'x.XGetGeometry.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.c_void_p] * 7',
  'x.XMoveResizeWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]',
  'x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]',
  'd = x.XOpenDisplay(None)',
  'if not d: sys.exit("no X display")',
  'root, parent, kids, n = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()',
  'x.XQueryTree(d, x.XDefaultRootWindow(d), ctypes.byref(root), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n))',
  'w, h = int(sys.argv[1]), int(sys.argv[2])',
  'done = 0',
  'for i in range(n.value):',
  '    r, gx, gy, gw, gh, b, dep = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_int(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()',
  '    if x.XGetGeometry(d, kids[i], *(ctypes.byref(v) for v in (r, gx, gy, gw, gh, b, dep))) and gw.value > 300:',
  '        x.XMoveResizeWindow(d, kids[i], 0, 0, w, h)',
  '        done += 1',
  'x.XSync(d, 0)',
  'sys.exit(0 if done else "no top-level window to size")',
].join('\n')

// ---- the actions a step may name (tests/unit/test_editor_clip.py reads this list) ----
const ACTIONS = ['click_text', 'click_button', 'click_tab', 'fill', 'login', 'wait_button', 'wait_text', 'menu', 'debugger', 'watch', 'rest_upload']

function admin() {
  const saved = JSON.parse(readFileSync(adminFile, 'utf-8'))
  if (!saved.user || !saved.password) throw new Error('the runtime user file has no user or password')
  return saved
}

// ---- what a recorded frame may not show (steps file: screen_text) ----
// The Editor's Console prints the project folder when it builds, so the driver reads the page text after
// every recorded step. A hit fails the step; the note names the rule by number, never the text found.
async function screenLeak(page) {
  const text = await page.evaluate(() => document.body.innerText)
  const rules = [...steps.screen_text.forbidden, process.env.HOME || '']
  const hit = rules.findIndex((word) => word.length > 1 && text.includes(word))
  if (hit >= 0) return hit < steps.screen_text.forbidden.length ? `forbidden text #${hit + 1}` : 'the HOME folder'
  const secret = admin().password
  return text.includes(secret) ? 'the runtime user\'s secret' : ''
}

async function act(page, step) {
  const t = seconds(step)
  switch (step.do) {
    case 'click_text':
      await page.getByText(fillIn(step.text), { exact: true }).first().click({ timeout: t })
      return ''
    case 'click_button': {
      const button = page.getByRole('button', { name: step.name, exact: true }).first()
      // optional: a button that may not be there (the Editor's update note needs the network).
      if (step.optional) {
        const shown = await button.waitFor({ timeout: (step.wait_s ?? 0) * 1000 }).then(() => true, () => false)
        if (!shown) return 'not shown'
      }
      await button.click({ timeout: t })
      return ''
    }
    case 'click_tab':
      await page.getByRole('tab', { name: fillIn(step.name) }).first().click({ timeout: t })
      return ''
    case 'fill': {
      const field = page.getByPlaceholder(step.placeholder).first()
      await field.click({ timeout: t })
      await field.fill('')
      await field.pressSequentially(fillIn(step.value), { delay: 60 })
      await field.press('Tab')
      return ''
    }
    case 'login': {
      const { user, password } = admin()
      await page.getByPlaceholder('Enter username').fill(user, { timeout: t })
      await page.getByPlaceholder('Enter password').fill(password)
      await page.getByRole('button', { name: 'Login', exact: true }).click()
      await page.getByRole('button', { name: 'Disconnect', exact: true }).waitFor({ timeout: t })
      return 'recorder stopped while the user logged in'
    }
    case 'wait_button':
      await page.getByRole('button', { name: step.name, exact: true }).first().waitFor({ timeout: t })
      return ''
    case 'wait_text':
      await page.getByText(step.text).first().waitFor({ timeout: t })
      return step.record ? '' : 'recorder stopped during the wait'
    case 'menu':
      await page.getByRole('button', { name: step.button }).click({ timeout: t })
      await page.getByText(step.item, { exact: true }).click({ timeout: t })
      if (step.confirm) {
        // A running PLC is stopped first; the prompt only appears when one runs.
        await page.getByRole('button', { name: step.confirm, exact: true }).click({ timeout: 10000 }).catch(() => undefined)
      }
      return ''
    case 'debugger': {
      await page.getByRole('button', { name: 'Debugger', exact: true }).click({ timeout: t })
      // A program that differs from the runtime's would be offered for upload: that is a failed take.
      const mismatch = page.getByRole('dialog').filter({ hasText: /Program Mismatch|Connection Error|Not Connected/ })
      const panel = page.getByText('Variables', { exact: true }).first()
      await panel.or(mismatch.first()).waitFor({ timeout: t })
      if (await mismatch.count()) throw new Error('the Editor did not open the debugger on the running program')
      return ''
    }
    case 'watch': {
      for (const name of step.names) await page.getByText(name, { exact: true }).first().waitFor({ timeout: t })
      return `watched ${step.names.join(', ')}`
    }
    case 'rest_upload': {
      // Mode b: the program the Editor just built goes up over the runtime's REST API (scripts/rtclient.py).
      const built = join(workDir, 'project', 'build', 'OpenPLC Runtime v4', 'src')
      const code = [
        'import json, sys',
        'sys.path.insert(0, sys.argv[1])',
        'import rtclient',
        'rt = rtclient.Runtime(sys.argv[2])',
        'saved = json.load(open(sys.argv[3]))',
        'if rt.login(saved["user"], saved["password"]) != 200: sys.exit("login refused")',
        'code, _ = rt.upload(rtclient.zip_payload(sys.argv[4]))',
        'if code != 200: sys.exit(f"upload HTTP {code}")',
        'done = rt.wait_compiled(int(sys.argv[5]))',
        'sys.exit(0 if done.get("status") == "SUCCESS" else "compilation did not succeed")',
      ].join('\n')
      const r = spawnSync('python3', ['-I', '-c', code, join(repo, 'scripts'), `https://${runtimeIp}:8443`, adminFile, built,
        String(steps.timeouts_s.upload)], { encoding: 'utf-8' })
      if (r.status !== 0) throw new Error(`REST upload failed: ${(r.stderr || '').trim().split('\n').pop()}`)
      return 'uploaded over REST (the API the Editor uses)'
    }
    default:
      throw new Error(`unknown action ${step.do}`)
  }
}

// ---- Editor start-up, as in editor-build.mjs ----
rmSync(workDir, { recursive: true, force: true })
mkdirSync(workDir, { recursive: true })
mkdirSync(segDir, { recursive: true })
const project = join(workDir, 'project')
const userData = join(workDir, 'userdata')
cpSync(projectSrc, project, { recursive: true })
const history = join(userData, 'User', 'History')
mkdirSync(history, { recursive: true })
const now = new Date().toISOString()
writeFileSync(join(history, 'projects.json'), JSON.stringify([
  { name: projectName, path: project, projectFilePath: join(project, 'project.json'), createdAt: now, lastOpenedAt: now },
]))
writeFileSync(join(history, 'libraries.json'), '[]')
const runtimeDir = join(userData, 'User', 'Runtime')
mkdirSync(runtimeDir, { recursive: true })
writeFileSync(join(runtimeDir, 'arduino-core-control.json'), '[]')
writeFileSync(join(runtimeDir, 'arduino-library-control.json'), '[]')

const tsv = join(workDir, 'steps.tsv')
writeFileSync(tsv, '')
const record = (id, ok, step, note) =>
  appendFileSync(tsv, [id, ok ? 'PASS' : 'FAIL', step.do || '-', step.record ? 'rec' : 'norec',
    step.record ? `seg-${String(segment).padStart(2, '0')}` : '-', note.replaceAll(/[\t\n]/g, ' ')].join('\t') + '\n')

const child = spawn(editorBin, ['--no-sandbox', `--user-data-dir=${userData}`, '--remote-debugging-port=0'], {
  env: { ...process.env, NODE_ENV: 'production' },
  stdio: ['ignore', 'ignore', 'ignore'],
})

let status = 1
let page
let browser
try {
  const plan = steps.modes[steps.mode]
  if (!plan) throw new Error(`no steps for mode ${steps.mode}`)
  for (const step of plan) if (!ACTIONS.includes(step.do)) throw new Error(`step ${step.id}: unknown action ${step.do}`)

  const portFile = join(userData, 'DevToolsActivePort')
  let deadline = Date.now() + 90000
  while (!existsSync(portFile) && Date.now() < deadline) await sleep(500)
  if (!existsSync(portFile)) throw new Error('the Editor did not open a DevTools port')
  const port = readFileSync(portFile, 'utf-8').split('\n')[0].trim()
  browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)
  deadline = Date.now() + 90000
  while (!page && Date.now() < deadline) {
    for (const context of browser.contexts()) for (const w of context.pages()) if (w.url().includes('index.html')) page = w
    if (!page) await sleep(500)
  }
  if (!page) throw new Error('main window never appeared')
  // Size the real window to the whole screen: the recorder grabs the X display, not the page, and
  // Electron answers neither Browser.setWindowBounds nor window.resizeTo. Xvfb has no window manager,
  // so the top-level windows are resized with Xlib directly.
  const { width, height } = steps.screen
  const resized = spawnSync('python3', ['-I', '-c', X11_FILL, String(width), String(height)], { encoding: 'utf-8' })
  if (resized.status !== 0) throw new Error(`could not size the Editor window: ${(resized.stderr || '').trim().split('\n').pop()}`)
  deadline = Date.now() + 10000
  while (Date.now() < deadline && (await page.evaluate(() => window.innerWidth)) < width) await sleep(250)
  if ((await page.evaluate(() => window.innerWidth)) < width) throw new Error('the Editor window did not grow to the screen size')
  await page.waitForLoadState('domcontentloaded')
  await page.getByText(projectName, { exact: true }).first().waitFor({ timeout: 60000 })
  await sleep(1500)

  for (const step of plan) {
    if (step.record) startSegment()
    else await stopSegment()
    try {
      const note = await act(page, step)
      if (step.hold_s) await sleep(step.hold_s * 1000)
      const leak = step.record ? await screenLeak(page) : ''
      if (leak) throw new Error(`a recorded frame shows ${leak}`)
      record(step.id, true, step, note)
    } catch (error) {
      record(step.id, false, step, error instanceof Error ? error.message.split('\n')[0] : String(error))
      await page.screenshot({ path: join(workDir, `fail-${step.id}.png`) }).catch(() => undefined)
      throw error
    }
  }
  await stopSegment()
  writeFileSync(join(workDir, 'clip-ok'), `${steps.mode}\n`)
  status = 0
} catch (error) {
  console.error(`editor-clip: ${error instanceof Error ? error.message.split('\n')[0] : String(error)}`)
  if (page) writeFileSync(join(workDir, 'editor-failure.txt'), await page.locator('body').innerText().catch(() => ''))
} finally {
  await stopSegment()
  await browser?.close().catch(() => undefined)
  child.kill('SIGTERM')
  await sleep(3000)
  if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL')
}
process.exit(status)
