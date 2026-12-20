$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
Copy-Item node_modules/gsap/dist/gsap.min.js graphics
& ./node_modules/.bin/hyperframes.cmd render graphics --quality draft -o "$env:TEMP/clipper-intro.mp4"
if ($LASTEXITCODE) { throw "HyperFrames render failed" }
Copy-Item "$env:TEMP/clipper-intro.mp4" graphics/intro.mp4
