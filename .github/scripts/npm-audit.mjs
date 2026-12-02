import { spawnSync } from 'node:child_process'
import { appendFileSync } from 'node:fs'
import { basename } from 'node:path'

const app = basename(process.cwd())
if (app !== 'web' && app !== 'mobile') {
  throw new Error('Run the audit from web/ or mobile/.')
}

const severities = ['critical', 'high', 'moderate', 'low', 'info']

function audit(label, options) {
  const windows = process.platform === 'win32'
  const args = ['audit', '--package-lock-only', '--ignore-scripts', '--json', ...options]
  const result = spawnSync(windows ? 'cmd.exe' : 'npm',
    windows ? ['/d', '/s', '/c', ['npm.cmd', ...args].join(' ')] : args,
    { encoding: 'utf8', maxBuffer: 16 * 1024 * 1024 },
  )

  let report
  try {
    report = JSON.parse(result.stdout)
  } catch {
    throw new Error(label + ' npm audit did not return a JSON report.')
  }
  const counts = report.metadata?.vulnerabilities
  if (result.error || ![0, 1].includes(result.status) || report.error
    || report.auditReportVersion !== 2 || !report.vulnerabilities || !counts
    || ![...severities, 'total'].every(level => Number.isInteger(counts[level]) && counts[level] >= 0)
    || (result.status === 1 && counts.total === 0)) {
    throw new Error(label + ' npm audit failed to return a valid advisory report.')
  }
  return report
}

const all = audit('Complete graph', [])
const production = audit('Production npm graph', ['--omit=dev'])

function summaryRow(label, report) {
  const counts = report.metadata.vulnerabilities
  return '| ' + [label, ...severities.map(level => counts[level]), counts.total].join(' | ') + ' |'
}

const names = new Set([...Object.keys(all.vulnerabilities), ...Object.keys(production.vulnerabilities)])
const summary = [
  '## npm audit — ' + app,
  '',
  '| npm graph | Critical | High | Moderate | Low | Info | Total |',
  '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
  summaryRow('Complete', all),
  summaryRow('Without devDependencies', production),
  '',
  'The production npm graph can include build-time tools, especially with Expo. It does not identify the code packaged in the application.',
  'Advisories are reported on every run. A failed or invalid audit fails the job.',
]

if (names.size > 0) {
  summary.push('', '| Package | Complete graph | Without devDependencies | Advisories / dependency |',
    '| --- | --- | --- | --- |')
  for (const name of [...names].sort()) {
    const full = all.vulnerabilities[name]
    const prod = production.vulnerabilities[name]
    const sources = [...(full?.via ?? []), ...(prod?.via ?? [])]
    const details = new Set(sources.map(entry =>
      typeof entry === 'string' ? entry : entry.url?.match(/GHSA-[a-z0-9-]+/)?.[0] ?? ('npm #' + entry.source),
    ))
    const cells = [name, full?.severity ?? '—', prod?.severity ?? '—', [...details].join(', ')]
    summary.push('| ' + cells.map(value => value.replace(/[\r\n|<>]/g, ' ')).join(' | ') + ' |')
  }
  if (process.env.GITHUB_ACTIONS === 'true') {
    console.log('::warning::npm audit found advisories in ' + app + '. See the job summary.')
  }
}

const report = summary.join('\n') + '\n'
console.log(report)
if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, report)
