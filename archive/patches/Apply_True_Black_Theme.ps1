$ErrorActionPreference = "Stop"

$path = Join-Path $PSScriptRoot "qml\Main.qml"

if (!(Test-Path $path)) {
    throw "Cannot find qml\Main.qml."
}

$original = [System.IO.File]::ReadAllText($path)
$qml = $original.Replace("`r`n", "`n")

# Locate the root background and stable palette boundary.
$titlePos = $qml.IndexOf('title: "TJAPlaylister"')
if ($titlePos -lt 0) { throw "Application title not found." }

$afterTitle = $qml.Substring($titlePos)
$rootColor = [regex]::Match(
    $afterTitle,
    '(?m)^[ \t]*color:\s*"#[0-9A-Fa-f]{6}"[ \t]*$'
)

if (!$rootColor.Success) { throw "Root background color not found." }

$baseFont = [regex]::Match(
    $qml,
    '(?m)^[ \t]*property\s+real\s+baseFontScale\s*:'
)

if (!$baseFont.Success) { throw "Palette boundary not found." }

$rootColorStart = $titlePos + $rootColor.Index
$rootLineStart = $qml.LastIndexOf("`n", $rootColorStart) + 1
$baseLineStart = $qml.LastIndexOf("`n", $baseFont.Index) + 1

if ($baseLineStart -le $rootLineStart) {
    throw "Unexpected QML palette structure."
}

# Rebuild the palette without depending on its previous color values.
$palette = @'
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

$qml = $qml.Substring(0, $rootLineStart) +
$palette.Replace("`r`n", "`n") +
$qml.Substring($baseLineStart)

# Save category color functions for an exact preservation check.
$categoryStart = "    function categoryFillColor(value) {"
$categoryEnd = "    function difficultyText(levels) {"

$start = $qml.IndexOf($categoryStart)
$end = $qml.IndexOf($categoryEnd, $start)

if ($start -lt 0 -or $end -lt 0) {
    throw "Category color functions not found."
}

$categoryBlock = $qml.Substring($start, $end - $start)

# Apply surface/text/accent changes everywhere EXCEPT category functions.
$before = $qml.Substring(0, $start)
$after = $qml.Substring($end)

$colors = [ordered]@{
    '#060809' = '#151515'
    '#07090b' = '#151515'
    '#080a0c' = '#151515'
    '#080b0d' = '#101010'
    '#090c0f' = '#151515'
    '#090d10' = '#101010'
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
    '#be292f' = '#C93616'
    '#ff6868' = '#FF704B'
    '#ff8585' = '#FF8A6D'
    '#ff9292' = '#FF8A6D'

    '#F8F0DA' = '#EEEEEE'
    '#BD3D31' = '#EF451A'
    '#57B8CA' = '#40A7FF'
    '#EE6F5E' = '#EF451A'
}

foreach ($entry in $colors.GetEnumerator()) {
    $before = $before.Replace($entry.Key, $entry.Value)
    $after = $after.Replace($entry.Key, $entry.Value)
}

# Yellow remains an intentional third accent.
$after = $after.Replace('"#E5BC71"', 'window.taikoYellow')
$after = $after.Replace('"#8b7448"', 'window.taikoYellow')
$after = $after.Replace('"#c58a65"', 'window.taikoYellow')
$after = $after.Replace('"#c46a59"', 'window.taikoRed')

$qml = $before + $categoryBlock + $after

# Verify theme and category preservation.
$checkStart = $qml.IndexOf($categoryStart)
$checkEnd = $qml.IndexOf($categoryEnd, $checkStart)

if ($qml.Substring($checkStart, $checkEnd - $checkStart) -cne $categoryBlock) {
    throw "Category colors changed. Nothing written."
}

foreach ($required in @(
        'color: "#000000"',
        'property color panel: "#050505"',
        'property color surface: "#151515"',
        'property color taikoRed: "#EF451A"',
        'property color blue: "#40A7FF"',
        'property color taikoYellow: "#E5BC71"',
        'id: activityBounceTrack'
    )) {
    if (!$qml.Contains($required)) {
        throw "Validation failed: $required"
    }
}

# Restore original line endings.
if ($original.Contains("`r`n")) {
    $qml = $qml.Replace("`n", "`r`n")
}

# Numbered backup.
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
    throw "Write failed. Original restored."
}

Write-Host ""
Write-Host "TRUE BLACK THEME APPLIED" -ForegroundColor Green
Write-Host "Category colors preserved."
Write-Host "Yellow accent preserved."
Write-Host "Working indicator preserved."
Write-Host "Backup: $backup"