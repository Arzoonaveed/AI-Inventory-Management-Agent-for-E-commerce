param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet('local', 'cloud')]
    [string]$Mode
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $projectRoot '.env'
$examplePath = Join-Path $projectRoot '.env.example'

if (-not (Test-Path -LiteralPath $envPath)) {
    Copy-Item -LiteralPath $examplePath -Destination $envPath
}

$lines = [System.Collections.Generic.List[string]]::new()
Get-Content -LiteralPath $envPath | ForEach-Object { $lines.Add($_) }

function Get-EnvValue([string]$Name, [string]$Default = '') {
    foreach ($line in $lines) {
        if ($line -match "^\s*$([regex]::Escape($Name))=(.*)$") {
            return $Matches[1].Trim().Trim('"').Trim("'")
        }
    }
    return $Default
}

if ($Mode -eq 'local') {
    $settings = [ordered]@{
        LLM_MODE = 'local'
        LLM_BASE_URL = 'http://localhost:11434/v1'
        LLM_LOCAL_BASE_URL = 'http://localhost:11434/v1'
        LLM_MODEL = 'llama3.2:3b'
        LLM_BENCHMARK_MODELS = 'qwen3:0.6b,qwen3:1.7b,qwen3:4b,llama3.2:1b,llama3.2:3b'
        OLLAMA_BASE_URL = 'http://localhost:11434/v1'
        OLLAMA_MODEL = 'llama3.2:3b'
        OLLAMA_BENCHMARK_MODELS = 'qwen3:0.6b,qwen3:1.7b,qwen3:4b,llama3.2:1b,llama3.2:3b'
    }
} else {
    $apiKey = Get-EnvValue 'LLM_API_KEY' (Get-EnvValue 'OLLAMA_API_KEY')
    if ([string]::IsNullOrWhiteSpace($apiKey)) {
        throw 'Cloud API key is empty. Add it to LLM_API_KEY in .env, then run this command again.'
    }
    $cloudModel = Get-EnvValue 'LLM_CLOUD_MODEL' 'gemma4:31b'
    $settings = [ordered]@{
        LLM_MODE = 'cloud'
        LLM_BASE_URL = 'https://ollama.com/v1'
        LLM_CLOUD_BASE_URL = 'https://ollama.com/v1'
        LLM_MODEL = $cloudModel
        LLM_BENCHMARK_MODELS = 'gpt-oss:20b,gemma4:31b,nemotron-3-nano:30b,beam,gemma4:cloud'
        OLLAMA_BASE_URL = 'https://ollama.com/v1'
        OLLAMA_MODEL = $cloudModel
        OLLAMA_BENCHMARK_MODELS = 'gpt-oss:20b,gemma4:31b,nemotron-3-nano:30b,beam,gemma4:cloud'
    }
}

foreach ($key in $settings.Keys) {
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$([regex]::Escape($key))=") {
            $lines[$i] = "$key=$($settings[$key])"
            $found = $true
        }
    }
    if (-not $found) { $lines.Add("$key=$($settings[$key])") }
}

[System.IO.File]::WriteAllLines($envPath, $lines, [System.Text.UTF8Encoding]::new($false))
Write-Output "InventraAI is configured for $Mode Ollama models. Restart the backend to apply the change."
