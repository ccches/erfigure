<#
    draw.ps1 - one-shot wrapper for Windows PowerShell.

    Runs the erfigure CLI and, when the output is an SVG, optionally renders a
    PNG next to it. Exits non-zero when a self-check fails.

    Usage (arguments are forwarded verbatim to scripts/erfigure.py):
      .\draw.ps1 gen    .\examples\case1-from-ddl\spec.json -o .\out\fig.svg
      .\draw.ps1 detail .\examples\case2-detail\spec.json   -o .\out\detail.svg
      .\draw.ps1 from-ddl .\examples\case1-from-ddl\schema.sql `
                        -c .\examples\case1-from-ddl\config.json `
                        -o .\out\spec.json --svg .\out\fig.svg
      .\draw.ps1 check  .\examples\case1-from-ddl\spec.json

    Recognised wrapper switches (consumed here, not forwarded):
      -NoPng        skip PNG rendering
      -Python <exe> use a specific interpreter (otherwise auto-detected)

    NOTE: this file MUST be stored as UTF-8 WITH BOM. PowerShell 5.1 reads
    BOM-less UTF-8 as GBK and mangles non-ASCII bytes. All content here is
    ASCII for that reason.
    NOTE: uses the automatic $args variable rather than a param() block with
    ValueFromRemainingArguments, which does not bind reliably in PowerShell 5.1.
#>
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($args.Count -eq 0) {
    Write-Output 'usage: .\draw.ps1 <erfigure args> [-NoPng] [-Python <exe>]'
    Write-Output 'example: .\draw.ps1 gen .\examples\case1-from-ddl\spec.json -o .\out\fig.svg'
    exit 1
}

# ---- split wrapper switches from arguments destined for the CLI ----
$noPng = $false
$pyHint = $null
$rest = @()
for ($i = 0; $i -lt $args.Count; $i++) {
    $a = [string]$args[$i]
    if ($a -eq '-NoPng') { $noPng = $true; continue }
    if ($a -eq '-Python') { $i++; $pyHint = [string]$args[$i]; continue }
    $rest += $a
}

# ---- locate a Python interpreter (no hardcoded absolute paths) ----
$cands = @()
if ($pyHint) { $cands += $pyHint }
if ($env:PYTHON) { $cands += $env:PYTHON }
$cands += @('python', 'python3', 'py')

$py = $null
foreach ($c in $cands) {
    $cmd = Get-Command $c -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) { $py = $cmd.Source; break }
}
if (-not $py) {
    Write-Output 'error: no Python interpreter found. Install Python 3.8+, or use -Python "<exe>", or set $env:PYTHON.'
    exit 2
}
$env:PYTHONIOENCODING = 'utf-8'

# Windows PowerShell 5.1 renders UTF-8 stdout as GBK, so the generator's Chinese
# log lines come out mangled. Force the console to UTF-8 before spawning it.
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
try { $OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}

Write-Output "python: $py"
Write-Output '== run erfigure =='

# With $ErrorActionPreference='Stop', ANY stderr written by a native command is
# treated as a terminating error and kills this script - including harmless
# warnings. Temporarily relax it around every spawned process, then restore.
$pref = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
& $py (Join-Path $here 'erfigure.py') @rest
$code = $LASTEXITCODE
$ErrorActionPreference = $pref

if ($code -ne 0) {
    Write-Output "FAILED: self-check did not pass (exit $code)"
    exit $code
}

# ---- optional PNG: only for -o/--out/--svg arguments ending in .svg ----
if ($noPng) { Write-Output 'done'; exit 0 }

$svgOuts = @()
$prev = ''
foreach ($a in $rest) {
    if ($prev -eq '-o' -or $prev -eq '--out' -or $prev -eq '--svg') {
        if ([string]$a -like '*.svg') { $svgOuts += [string]$a }
    }
    $prev = [string]$a
}

if ($svgOuts.Count -eq 0) { Write-Output 'done'; exit 0 }

$node = Get-Command node -ErrorAction SilentlyContinue
if ($node) {
    Write-Output '== render PNG (optional) =='
    # Pipe stderr through Write-Output so PowerShell does not wrap it in a red
    # NativeCommandError block - a missing optional dependency is a normal
    # outcome here, not an error condition.
    $pref2 = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $node.Source (Join-Path $here 'render_svg2png.js') @svgOuts 2>&1 |
        ForEach-Object { Write-Output "$_" }
    $ErrorActionPreference = $pref2
} else {
    Write-Output 'note: node not found, PNG skipped (SVG is enough)'
}

Write-Output 'done'
