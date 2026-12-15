# Render every slide of Speaking_Machine.pptx to PNG with PowerPoint (for visual checks).
# Usage: powershell -File presentation/render_slides.ps1 [-OutDir <folder>]
param([string]$OutDir = "$env:TEMP\speaking_machine_render")

$pptx = Join-Path $PSScriptRoot "Speaking_Machine.pptx"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Get-ChildItem $OutDir -Filter "slide_*.png" | Remove-Item -Force

$app = New-Object -ComObject PowerPoint.Application
try {
    # Open(FileName, ReadOnly, Untitled, WithWindow)
    $pres = $app.Presentations.Open($pptx, -1, 0, 0)
    for ($i = 1; $i -le $pres.Slides.Count; $i++) {
        $pres.Slides.Item($i).Export((Join-Path $OutDir ("slide_{0:D2}.png" -f $i)), "PNG", 1600, 900)
    }
    $pres.Close()
} finally {
    $app.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
Write-Output "Rendered to $OutDir"
