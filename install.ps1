$ErrorActionPreference = 'Stop'
$repo = Join-Path $PSScriptRoot 'douyin-downloader'
$venvPython = Join-Path $repo '.venv\Scripts\python.exe'

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw '缺少 Git。请先从 https://git-scm.com/download/win 安装 Git。'
}

$pythonCommand = $null
$pythonPrefix = @()
$candidates = @(
    @{ Command = (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'); Prefix = @() },
    @{ Command = 'py'; Prefix = @('-3') },
    @{ Command = 'python'; Prefix = @() }
)
foreach ($candidate in $candidates) {
    if (-not (Get-Command $candidate.Command -ErrorAction SilentlyContinue)) { continue }
    try {
        & $candidate.Command @($candidate.Prefix) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>$null
        if ($LASTEXITCODE -eq 0) {
            $pythonCommand = $candidate.Command
            $pythonPrefix = $candidate.Prefix
            break
        }
    } catch { }
}
if (-not $pythonCommand) { throw '需要 Python 3.10 或更高版本。请从 https://www.python.org/downloads/windows/ 安装。' }

if (-not (Test-Path (Join-Path $repo 'run.py'))) {
    & git clone https://github.com/jiji262/douyin-downloader.git $repo
    if ($LASTEXITCODE -ne 0) { throw '克隆上游下载器失败。' }
}
if (-not (Test-Path $venvPython)) {
    & $pythonCommand @pythonPrefix -m venv (Join-Path $repo '.venv')
    if ($LASTEXITCODE -ne 0) { throw '创建 Python 虚拟环境失败。' }
}
& $venvPython -m pip install -r (Join-Path $repo 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw '安装下载器依赖失败。' }
& $venvPython -m pip install playwright
if ($LASTEXITCODE -ne 0) { throw '安装 Playwright 失败。' }
& $venvPython -m playwright install chromium
if ($LASTEXITCODE -ne 0) { throw '安装 Chromium 失败。' }

if (-not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -ne 0) { Write-Warning 'FFmpeg 自动安装失败。视频校验需要 FFprobe。' }
    } else {
        Write-Warning '未找到 FFprobe。请安装 FFmpeg 并将 ffprobe 加入 PATH。'
    }
}

Write-Host '安装完成。运行 启动下载器.cmd 打开界面。'
