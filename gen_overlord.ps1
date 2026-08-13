Add-Type -AssemblyName System.Drawing

$srcPath = "C:\Users\冯涛\Desktop\ced4601efd4660a24dcdef915a16b136.jpg"
$outPath = "E:\ai agent包\高楼霸主.png"

$person = [System.Drawing.Image]::FromFile($srcPath)

$w = 1200; $h = 1800
$bmp = New-Object System.Drawing.Bitmap($w, $h)
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.SmoothingMode = "HighQuality"
$g.InterpolationMode = "HighQualityBicubic"

# === 1. 天空渐变 (深紫到橙红) ===
$skyRect = New-Object System.Drawing.Rectangle(0, 0, $w, [int]($h * 0.55))
$brush = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
    $skyRect,
    [System.Drawing.Color]::FromArgb(20, 10, 40),
    [System.Drawing.Color]::FromArgb(200, 80, 30),
    [System.Drawing.Drawing2D.LinearGradientMode]::Vertical
)
$g.FillRectangle($brush, $skyRect)
$brush.Dispose()

# === 2. 太阳光晕 ===
$sunX = [int]($w * 0.65); $sunY = [int]($h * 0.32); $sunR = 180
for ($i = $sunR; $i -gt 0; $i -= 5) {
    $alpha = [int](40 * (1 - $i / $sunR))
    $c = [System.Drawing.Color]::FromArgb($alpha, 255, 200, 80)
    $sb = New-Object System.Drawing.SolidBrush($c)
    $g.FillEllipse($sb, $sunX - $i/2, $sunY - $i/2, $i, $i)
    $sb.Dispose()
}

# === 3. 云层 ===
$rand = New-Object System.Random(42)
$cloudBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(180, 40, 20, 60))
for ($c = 0; $c -lt 15; $c++) {
    $cx = $rand.Next(-50, $w); $cy = $rand.Next(30, [int]($h*0.3))
    $cw = $rand.Next(120, 400); $ch = $rand.Next(30, 80)
    $g.FillEllipse($cloudBrush, $cx, $cy, $cw, $ch)
}
$lighterCloud = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(80, 255, 180, 60))
for ($c = 0; $c -lt 8; $c++) {
    $cx = $rand.Next(-50, $w); $cy = $rand.Next(50, [int]($h*0.25))
    $g.FillEllipse($lighterCloud, $cx, $cy, $rand.Next(80, 250), $rand.Next(20, 50))
}
$cloudBrush.Dispose(); $lighterCloud.Dispose()

# === 4. 高楼 ===
$buildingW = [int]($w * 0.38)
$buildingH = [int]($h * 0.62)
$buildingX = [int](($w - $buildingW) / 2)
$buildingY = [int]($h * 0.35)

# 楼体
$bldRect = New-Object System.Drawing.Rectangle($buildingX, $buildingY, $buildingW, $buildingH)
$bldBrush = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
    $bldRect,
    [System.Drawing.Color]::FromArgb(30, 30, 50),
    [System.Drawing.Color]::FromArgb(60, 60, 90),
    [System.Drawing.Drawing2D.LinearGradientMode]::Horizontal
)
$g.FillRectangle($bldBrush, $bldRect)
$bldBrush.Dispose()

# 窗户
$winOnBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(200, 255, 215, 0))
$winOffBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(80, 30, 30, 50))
for ($row = $buildingY + 20; $row -lt $buildingY + $buildingH - 20; $row += 35) {
    for ($col = $buildingX + 25; $col -lt $buildingX + $buildingW - 25; $col += 40) {
        $lit = $rand.Next(100) -gt 35
        $brush2 = if ($lit) { $winOnBrush } else { $winOffBrush }
        $g.FillRectangle($brush2, $col, $row, 8, 12)
    }
}
$winOnBrush.Dispose(); $winOffBrush.Dispose()

# 楼顶平台
$roofY = $buildingY - 8
$roofH = 18
$roofBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(60, 60, 70))
$g.FillRectangle($roofBrush, $buildingX - 5, $roofY, $buildingW + 10, $roofH)
$roofBrush.Dispose()
$edgePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(200, 200, 200, 200), 2)
$g.DrawLine($edgePen, $buildingX - 5, $roofY, $buildingX + $buildingW + 5, $roofY)
$g.DrawLine($edgePen, $buildingX - 5, $roofY + $roofH, $buildingX + $buildingW + 5, $roofY + $roofH)

# === 5. 人物背光 ===
$personW = 320; $personH = [int](320 * 128 / 108)
$personX = [int](($w - $personW) / 2)
$personY = $roofY - $personH + 20

$glowR = [int]([Math]::Max($personW, $personH) * 0.7)
$glowX = $personX + $personW/2 - $glowR/2
$glowY = $personY + $personH/2 - $glowR/2
for ($i = 8; $i -gt 0; $i--) {
    $alpha = [int](30 / $i)
    $gc = [System.Drawing.Color]::FromArgb($alpha, 255, 220, 80)
    $gsb = New-Object System.Drawing.SolidBrush($gc)
    $g.FillEllipse($gsb, $glowX - $i*12, $glowY - $i*12, $glowR + 2*$i*12, $glowR + 2*$i*12)
    $gsb.Dispose()
}

# === 6. 人物 ===
$g.DrawImage($person, $personX, $personY, $personW, $personH)

# === 7. 底部城市剪影 ===
$cityY = [int]($h * 0.84)
$cityBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(10, 8, 20))
$cityPts = New-Object System.Collections.ArrayList
[void]$cityPts.Add([System.Drawing.Point]::new(0, $h))
[void]$cityPts.Add([System.Drawing.Point]::new(0, $cityY + 80))
for ($x = 0; $x -lt $w; $x += 60) {
    $bh = $rand.Next(30, 160)
    $bw = $rand.Next(30, 100)
    [void]$cityPts.Add([System.Drawing.Point]::new($x, $cityY + $bh))
    [void]$cityPts.Add([System.Drawing.Point]::new([Math]::Min($x + $bw, $w), $cityY + $bh))
}
[void]$cityPts.Add([System.Drawing.Point]::new($w, $cityY + 80))
[void]$cityPts.Add([System.Drawing.Point]::new($w, $h))
$g.FillPolygon($cityBrush, $cityPts.ToArray())
$cityBrush.Dispose()

# === 8. 文字 ===
$font = New-Object System.Drawing.Font("Microsoft YaHei", 48, [System.Drawing.FontStyle]::Bold)
$textBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(230, 255, 215, 0))
$sf = New-Object System.Drawing.StringFormat
$sf.Alignment = "Center"
$g.DrawString("一方霸主", $font, $textBrush, [System.Drawing.RectangleF]::new(0, $personY - 100, $w, 80), $sf)
$font2 = New-Object System.Drawing.Font("Microsoft YaHei", 22, [System.Drawing.FontStyle]::Regular)
$subBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(180, 220, 200, 180))
$g.DrawString("凌 云 之 巅  ·  俯 瞰 众 生", $font2, $subBrush, [System.Drawing.RectangleF]::new(0, $personY - 50, $w, 40), $sf)

# === 保存 ===
$bmp.Save($outPath, [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose(); $person.Dispose()
$font.Dispose(); $textBrush.Dispose(); $subBrush.Dispose(); $sf.Dispose(); $edgePen.Dispose()

Write-Host "Done: $outPath ($w x $h)"
