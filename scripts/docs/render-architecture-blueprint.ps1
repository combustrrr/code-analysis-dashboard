param(
    [string]$Source = "docs/architecture/ARCHITECTURE_BLUEPRINT.md",
    [string]$OutputDirectory = "docs/architecture/diagrams"
)

$ErrorActionPreference = "Stop"
$sourcePath = (Resolve-Path -LiteralPath $Source).Path
$outputPath = (Resolve-Path -LiteralPath $OutputDirectory).Path
$markdown = [System.IO.File]::ReadAllText($sourcePath)
$matches = [regex]::Matches($markdown, '(?ms)^```mermaid\r?\n(?<source>.*?)\r?\n```')
$names = @(
    '01-system-context',
    '02-runtime-components',
    '03-end-to-end-analysis',
    '04-onboarding-lifecycle',
    '05-scanner-routing',
    '06-identity-publication',
    '07-governed-ai',
    '08-delivery-promotion'
)
if ($matches.Count -ne $names.Count) {
    throw "Expected $($names.Count) Mermaid blocks, found $($matches.Count)."
}

$temporary = Join-Path ([System.IO.Path]::GetTempPath()) ("architecture-blueprint-" + [guid]::NewGuid())
[System.IO.Directory]::CreateDirectory($temporary) | Out-Null
try {
    for ($index = 0; $index -lt $names.Count; $index++) {
        $inputPath = Join-Path $temporary ($names[$index] + '.mmd')
        $pngPath = Join-Path $outputPath ($names[$index] + '.png')
        [System.IO.File]::WriteAllText($inputPath, $matches[$index].Groups['source'].Value, [System.Text.UTF8Encoding]::new($false))
        & npx --yes '@mermaid-js/mermaid-cli@12.2.0' -i $inputPath -o $pngPath --size 1568 -b white
        if ($LASTEXITCODE -ne 0) { throw "Mermaid rendering failed for $($names[$index])." }
    }

    Add-Type -AssemblyName System.Drawing
    $images = @($names | ForEach-Object { [System.Drawing.Image]::FromFile((Join-Path $outputPath ($_.ToString() + '.png'))) })
    try {
        $horizontalGap = 128
        $verticalGap = 160
        $width = $images[0].Width + $horizontalGap + $images[1].Width
        $rowHeights = @(0, 2, 4, 6 | ForEach-Object { [Math]::Max($images[$_].Height, $images[$_ + 1].Height) })
        $height = ($rowHeights | Measure-Object -Sum).Sum + ($verticalGap * 3)
        $canvas = [System.Drawing.Bitmap]::new($width, $height)
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($canvas)
            try {
                $graphics.Clear([System.Drawing.Color]::White)
                $graphics.CompositingQuality = [System.Drawing.Drawing2D.CompositingQuality]::HighQuality
                $graphics.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $y = 0
                for ($row = 0; $row -lt 4; $row++) {
                    $left = $images[$row * 2]
                    $right = $images[$row * 2 + 1]
                    $graphics.DrawImage($left, 0, $y, $left.Width, $left.Height)
                    $graphics.DrawImage($right, $left.Width + $horizontalGap, $y, $right.Width, $right.Height)
                    $y += $rowHeights[$row] + $verticalGap
                }
            } finally { $graphics.Dispose() }
            $canvas.Save((Join-Path $outputPath 'architecture-blueprint-overview.png'), [System.Drawing.Imaging.ImageFormat]::Png)
        } finally { $canvas.Dispose() }
    } finally { $images | ForEach-Object { $_.Dispose() } }
} finally {
    if ([System.IO.Directory]::Exists($temporary)) {
        [System.IO.Directory]::Delete($temporary, $true)
    }
}
