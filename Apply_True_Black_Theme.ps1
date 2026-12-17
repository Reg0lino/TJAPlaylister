$ErrorActionPreference = "Stop"

$root = $PSScriptRoot
$path = Join-Path $root "qml\Main.qml"

if (!(Test-Path $path)) {
    throw "Could not find qml\Main.qml. Place this script in the project root."
}

$qml = [System.IO.File]::ReadAllText($path)
$original = $qml

# Require the expected starting palette.
$oldPalette = @'
    color: "#050607"

    property color panel: "#090b0d"
    property color panelAlt: "#0d1013"
    property color line: "#30373e"
    property color muted: "#9ca7ad"
    property color textMain: "#F8F0DA"
    property color taikoRed: "#BD3D31"
    property color blue: "#57B8CA"
    property color coral: "#EE6F5E"
'@

$newPalette = @'
    color: "#000000"

    // Taiko suite dark palette
    property color panel: "#050505"
    property color panelAlt: "#151515"
    property color surface: "#151515"

    property color line: "#292929"
    property color borderSubtle: "#343434"

    property color textMain: "#EEEEEE"
    property color textBright: "#FFFFFF"
    property color textSecondary: "#A0A0A0"
    property color muted: "#777777"

    property color taikoRed: "#EF451A"
    property color blue: "#40A7FF"
    property color coral: "#EF451A"
    property color taikoYellow: "#E5BC71"
'@

function Replace-Once {
    param(
        [string]$Source,
        [string]$Old,
        [string]$New,
        [string]$Label
    )

    $count = ([regex]::Matches(
        $Source, [regex]::Escape($Old)
    )).Count

    if ($count -ne 1) {
        throw "$Label`: expected one match, found $count. No files changed."
    }

    return $Source.Replace($Old, $New)
}

# Normalize line endings for reliable matching.
$qml = $qml.Replace("`r`n", "`n")
$oldPalette = $oldPalette.Replace("`r`n", "`n")
$newPalette = $newPalette.Replace("`r`n", "`n")

# Preserve category functions exactly.
$categoryStart = "    function categoryFillColor(value) {"
$categoryEnd = "    function difficultyText(levels) {"

$start = $qml.IndexOf($categoryStart)
$end = $qml.IndexOf($categoryEnd, $start)

if ($start -lt 0 -or $end -lt 0) {
    throw "Could not locate category color functions. No files changed."
}

$originalCategories = $qml.Substring($start, $end - $start)

# Replace the main palette.
$qml = Replace-Once $qml $oldPalette $newPalette "Main palette"

# Convert existing hardcoded colors to the new suite palette.
$colors = [ordered]@{
    '#050607' = '#000000'
    '#060809' = '#151515'
    '#07090b' = '#151515'
    '#080a0c' = '#151515'
    '#080b0d' = '#101010'
    '#090c0f' = '#151515'
    '#090d10' = '#101010'
    '#101519' = '#151515'
    '#14202a' = '#151515'
    '#17090b' = '#050505'

    '#020304' = '#000000'
    '#251619' = '#151515'
    '#201b10' = '#151515'

    '#18232c' = '#292929'
    '#111a21' = '#202020'
    '#1b2b39' = '#202020'
    '#172027' = '#202020'
    '#12191f' = '#202020'

    '#252a2f' = '#343434'
    '#20272d' = '#343434'
    '#30363b' = '#343434'
    '#64717b' = '#343434'
    '#22282e' = '#343434'
    '#1d242a' = '#292929'
    '#6d292e' = '#292929'

    '#3d454d' = '#777777'
    '#56616b' = '#777777'
    '#66717a' = '#777777'
    '#65717a' = '#777777'
    '#7f929c' = '#777777'
    '#77828c' = '#777777'
    '#9ca7ad' = '#777777'

    '#b9c7ce' = '#A0A0A0'
    '#b8c1c8' = '#A0A0A0'
    '#c4ccd2' = '#A0A0A0'
    '#9ca5ad' = '#A0A0A0'
    '#c0c7ce' = '#A0A0A0'

    '#FFF9F2' = '#FFFFFF'
    '#fff1f1' = '#FFFFFF'

    '#9db8d0' = '#40A7FF'

    '#7f2428' = '#EF451A'
    '#c46a59' = '#EF451A'
    '#be292f' = '#C93616'
    '#ff6868' = '#FF704B'
    '#ff8585' = '#FF8A6D'
    '#ff9292' = '#FF8A6D'

    '#c58a65' = '#E5BC71'
}

foreach ($entry in $colors.GetEnumerator()) {
    if (!$qml.Contains($entry.Key)) {
        throw "Expected color $($entry.Key) was not found. No files changed."
    }

    $qml = $qml.Replace($entry.Key, $entry.Value)
}

# Use the named yellow accent for existing yellow/gold details.
$qml = $qml.Replace('"#E5BC71"', 'window.taikoYellow')
$qml = $qml.Replace('"#8b7448"', 'window.taikoYellow')

# Update the highlighted library-count and TJA-count colors.
# These were handled by the color replacements above.

# Verify category colors remain completely unchanged.
$start = $qml.IndexOf($categoryStart)
$end = $qml.IndexOf($categoryEnd, $start)

$updatedCategories = $qml.Substring($start, $end - $start)

if ($updatedCategories -cne $originalCategories) {
    throw "Category colors changed unexpectedly. No files changed."
}

# Confirm the working indicator is still present.
if (!$qml.Contains("id: activityBounceTrack")) {
    throw "Working indicator missing. No files changed."
}

if (!$qml.Contains('property color taikoRed: "#EF451A"') -or
    !$qml.Contains('property color blue: "#40A7FF"') -or
    !$qml.Contains('property color taikoYellow: "#E5BC71"')) {
    throw "Palette validation failed. No files changed."
}

# Restore original line-ending style.
if ($original.Contains("`r`n")) {
    $qml = $qml.Replace("`n", "`r`n")
}

# Create numbered backup.
$backup = "$path.bak"
$i = 1

while (Test-Path $backup) {
    $backup = "$path.bak.{0:D3}" -f $i
    $i++
}

Copy-Item $path $backup

$temp = "$path.theme.tmp"

try {
    [System.IO.File]::WriteAllText(
        $temp,
        $qml,
        [System.Text.UTF8Encoding]::new($false)
    )

    Move-Item $temp $path -Force
}
catch {
    Copy-Item $backup $path -Force
    throw "Patch failed. Original QML restored from backup."
}

Write-Host ""
Write-Host "TRUE BLACK THEME APPLIED" -ForegroundColor Green
Write-Host "Background:       #000000"
Write-Host "Cards:            #151515"
Write-Host "Panel:            #050505"
Write-Host "Primary red:      #EF451A"
Write-Host "Secondary blue:   #40A7FF"
Write-Host "Yellow:           #E5BC71"
Write-Host ""
Write-Host "Category colors preserved."
Write-Host "Working indicator preserved."
Write-Host "Backup: $backup"