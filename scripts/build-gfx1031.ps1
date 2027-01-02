#Requires -Version 7.4
[CmdletBinding()]
param(
    [string]$Tools=$env:NEKKO_BUILD_TOOLS,
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+-feravolt\.[1-9]\d{0,4}$')][string]$Version,
    [switch]$Pinned
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
if ((git config --local --type=bool --default=false --get nekko.buildInRepo) -eq 'true') {
    & "$PSScriptRoot/enter-build-workspace.ps1"
    if (!$Tools) { $Tools = $env:NEKKO_BUILD_TOOLS }
}
if (!$IsWindows -or !$Tools) { throw 'Specify -Tools for the Windows x64 toolchain' }
$kit=(Resolve-Path -LiteralPath $Tools).Path
New-Item .scratch -ItemType Directory -Force | Out-Null
$baseVersion,$revision=$Version -split '-feravolt\.'
if ([int]$revision -gt 65535) { throw 'Windows version fields are 16-bit integers.' }
$nekkoURL='https://github.com/nekko-labs/nekko-agent.git'
function Get-ReviewedRefs([string]$url, [string]$ref, [string]$expected) {
    $refs=git ls-remote --exit-code $url $ref 'refs/pull/*/head'
    if ($refs -notcontains "$expected`t$ref") { throw "Review upstream $ref at $url before building" }
    $refs | Sort-Object
}
function Get-UpstreamSnapshot {
    $base=(Get-Content -Raw patches/base-commit).Trim()
    git merge-base --is-ancestor $base HEAD
    Get-ReviewedRefs $nekkoURL refs/heads/main $base
    Get-ReviewedRefs $atomicURL refs/heads/main $atomicPin
    Get-ReviewedRefs $sdURL refs/heads/master $sdPin
    Get-ReviewedRefs 'https://github.com/dkaraush/tinyasr.git' refs/heads/main (Get-Content -Raw patches/tinyasr/base-commit).Trim()
    $versions=git ls-remote --refs --tags $nekkoURL 'v*' | ForEach-Object {
        if ($_ -match 'refs/tags/v(\d+\.\d+\.\d+)$') { [version]$Matches[1] }
    }
    $latest=$versions | Sort-Object -Descending | Select-Object -First 1
    if ("$latest" -ne $baseVersion) { throw "Choose a fork revision of upstream $latest" }
}
$atomicURL='https://github.com/AtomicBot-ai/atomic-engine.git'
$sdURL='https://github.com/leejet/stable-diffusion.cpp.git'
$atomicPin='3742a223cf4f7c395b17acf443d020e41f303ba5'
$sdPin='cf692c31b0e1b3a4c2a537c61260ba2ed516c0b7'
if ($Pinned) {
    $release=git rev-parse --verify "refs/tags/v${Version}^{commit}"
    if ($release -ne (git rev-parse HEAD) -or (git status --porcelain --untracked-files=no)) {
        throw "Use -Pinned only from a clean checkout of v$Version"
    }
} else {
    python -B scripts/refresh-kilo.py
    $reviewed=Get-UpstreamSnapshot
    $main=(Get-Content -Raw patches/base-commit).Trim()
    git fetch --no-tags $nekkoURL $main
    git fetch --no-tags $nekkoURL "refs/tags/v$baseVersion"
    git merge-base --is-ancestor FETCH_HEAD $main
    python -B patches/export.py --check
}
function Initialize-EngineSource([string]$name, [string]$url, [string]$pin) {
    $dest="vendor/$name"
    if (!(Test-Path -LiteralPath $dest)) {
        git -c core.autocrlf=false clone --no-checkout --filter=blob:none $url $dest
        git -C $dest config core.autocrlf false
        git -C $dest checkout --detach $pin
        foreach($patch in Get-Content "patches/$name/series") {
            $file = (Resolve-Path "patches/$name/$patch").Path
            git -C $dest -c user.name='Nekko Build' -c user.email='build@localhost' am --keep-cr $file
            if($LASTEXITCODE){throw "Cannot apply $patch to $name"}
        }
        if($name -eq 'stable-diffusion.cpp') {
            git -C $dest submodule update --init --recursive --depth 1
        }
    }
    if(git -C $dest status --porcelain --untracked-files=no){throw "Uncommitted changes in $name"}
    git -C $dest merge-base --is-ancestor $pin HEAD
}
Initialize-EngineSource 'atomic-engine' $atomicURL $atomicPin
Initialize-EngineSource 'stable-diffusion.cpp' $sdURL $sdPin
if((git -C vendor/atomic-engine rev-parse 'HEAD^{tree}') -ne 'c47bcad71b5454daf17fc9e1b1bc6b6b1e50e72b'){throw 'Check the Atomic patch series'}
if((git -C vendor/stable-diffusion.cpp rev-parse 'HEAD^{tree}') -ne '17af63c4031e3ef651a1e2efb5544c3eb57e69ee'){throw 'Check the diffusion checkout'}
$vc="$kit\msvc\Contents\VC\Tools\MSVC\14.44.35207"
$sdk="$kit\sdk\c"
$inc="$sdk\Include\10.0.26100.0"
$env:PATH="$kit\rustup\toolchains\stable-x86_64-pc-windows-msvc\bin;$vc\bin\Hostx64\x64;$sdk\bin\10.0.26100.0\x64;$kit\hip\Lib\site-packages\cmake\data\bin;$kit\hip\Scripts;$env:PATH"
$env:LIB="$vc\lib\x64;$sdk\um\x64;$sdk\ucrt\x64"
$env:INCLUDE="$vc\include;$inc\um;$inc\shared;$inc\ucrt;$inc\winrt;$inc\cppwinrt"
$env:VCINSTALLDIR="$kit\msvc\Contents\VC\"
$env:VCToolsInstallDir="$vc\"
$env:WindowsSdkDir="$sdk\"
$env:WindowsSDKVersion="10.0.26100.0\"
$env:CMAKE_GENERATOR="Ninja"
$env:CARGO_PROFILE_RELEASE_OPT_LEVEL='3'
$env:CARGO_PROFILE_RELEASE_LTO='fat'
$env:CARGO_PROFILE_RELEASE_CODEGEN_UNITS='1'
$env:CARGO_PROFILE_RELEASE_INCREMENTAL='false'
$env:CARGO_BUILD_JOBS=[Environment]::ProcessorCount
$env:RUSTFLAGS='-C target-cpu=haswell'
$env:CFLAGS_x86_64_pc_windows_msvc='/O2 /Ob3 /arch:AVX2'
$env:CXXFLAGS_x86_64_pc_windows_msvc=$env:CFLAGS_x86_64_pc_windows_msvc
$ErrorActionPreference='Stop'
$hash='2076c0dc32095338841011431766d532479b50e1c37f17638325c792f37f9fdb'
Invoke-WebRequest "https://download.visualstudio.microsoft.com/download/pr/45d3b8dd-bced-4b37-9974-142f748d710c/$hash/Microsoft.VC.14.44.17.14.CRT.Redist.x64.OneCore.Desktop.base.vsix" -OutFile .scratch/vc.zip
if((Get-FileHash .scratch/vc.zip).Hash -ne $hash){throw 'VC runtime hash mismatch'}
Expand-Archive -LiteralPath .scratch/vc.zip -DestinationPath .scratch/vc -Force
$env:VCToolsRedistDir="$PWD\.scratch\vc\Contents\VC\Redist\MSVC\14.44.35112\onecore"
$crt=Get-ChildItem "$env:VCToolsRedistDir/x64/Microsoft.VC143.CRT/*.dll"
if(!$crt -or ($crt | Get-AuthenticodeSignature | Where-Object Status -ne 'Valid')){throw 'Verify Microsoft CRT signatures'}
$ErrorActionPreference='Stop'
$omp="$PWD\.scratch\openmp"
New-Item $omp -ItemType Directory -Force|Out-Null
Invoke-WebRequest 'https://conda.anaconda.org/conda-forge/win-64/llvm-openmp-23.1.7-ha52be66_0.conda' -OutFile "$omp\llvm.zip"
if((Get-FileHash "$omp\llvm.zip").Hash -ne '1061b2e62b871b6b4849ec434ebd0f51381a399bf74ee83af57cefd4acd947a5'){throw "OpenMP hash mismatch"}
Expand-Archive -LiteralPath "$omp\llvm.zip" -DestinationPath $omp -Force
Get-ChildItem $omp -Filter '*.zst' |ForEach-Object {tar.exe -xf $_.FullName -C $omp}

npm.cmd ci --ignore-scripts --no-audit --no-fund
node node_modules/electron/install.js
npm.cmd run build:core
npm.cmd run build --workspace=apps/cli
npm.cmd run build:app --prefix apps/cli
npm.cmd run typecheck -w @nekko-agent/desktop
npm.cmd exec -w @nekko-agent/desktop -- vitest run src/shellTexts.test.ts src/renderer/texts.test.ts
npm.cmd run build -w @nekko-agent/desktop
node scripts/third-party.mjs notices
$oldStrip=$env:CARGO_PROFILE_RELEASE_STRIP
try {
    $env:CARGO_PROFILE_RELEASE_STRIP='debuginfo'
    node scripts/build-agent-browser.mjs
} finally { $env:CARGO_PROFILE_RELEASE_STRIP=$oldStrip }
# ort-sys stages DirectML next to the Cargo build directory on Windows.
New-Item -ItemType Directory -Force -Path target/release/build/examples,target/release/build/deps | Out-Null
node apps/desktop/scripts/stage-daemon.mjs
$env:CFLAGS='-O3 -march=haswell -mtune=haswell'
$env:CXXFLAGS=$env:CFLAGS
$env:PYTHONUTF8="1"
python -B vendor/atomic-engine/terminal/tools/hip/gfx1031.py --tools $kit --jobs ([Environment]::ProcessorCount)
python -B vendor/atomic-engine/terminal/tools/hip/gfx1031.py --tools $kit --check
# Copying over a previous build would ship retired Strata files. Only prune
# generated Python modules in the two staging trees, never an installed app.
foreach ($base in 'target/release/atomic', 'apps/desktop/resources/bin/atomic') {
    foreach ($part in 'muse/terminal', 'terminal/tools/image/gate') {
        $folder = Join-Path $PWD "$base/$part"
        if (!(Test-Path -LiteralPath $folder)) { continue }
        for ($p = Get-Item -LiteralPath $folder; $p.FullName -ne $PWD.Path; $p = $p.Parent) {
            if (!$p -or $p.LinkType) { throw "Unexpected staging path $folder" }
        }
        if (Get-ChildItem -LiteralPath $folder -Recurse -Force -Attributes ReparsePoint) {
            throw "Unexpected staging link in $folder"
        }
        Remove-Item -LiteralPath $folder -Recurse
    }
}
python -B scripts/stage-atomic.py
$oldPath=$env:PATH
$ErrorActionPreference="Stop"
$rocm=(& "$kit\hip\Scripts\python.exe" -m rocm_sdk path --root).Trim()
$env:HIP_PLATFORM="amd"
$env:HIP_PATH=$rocm
$env:ROCM_PATH=$rocm
$env:HIP_DEVICE_LIB_PATH="$rocm\lib\llvm\amdgcn\bitcode"
$env:PATH="$rocm\bin;$rocm\lib\llvm\bin;$env:PATH"
$base='vendor/stable-diffusion.cpp'
$build="$base/build-hip"
$env:CFLAGS='-O3 -march=haswell -mtune=haswell'
$env:CXXFLAGS=$env:CFLAGS
$rp=$rocm.Replace('\','/')

cmake -S $base -B $build -G Ninja "-DCMAKE_C_FLAGS_RELEASE=-O3 -flto=thin -DNDEBUG" "-DCMAKE_CXX_FLAGS_RELEASE=-O3 -flto=thin -DNDEBUG" -DSD_HIPBLAS=ON -DSD_OPUS=ON "-DOpenMP_libomp_LIBRARY=$($PWD.Path.Replace('\','/'))/.scratch/openmp/Library/lib/libomp.lib" -DSD_SERVER_BUILD_FRONTEND=OFF -DSD_BUILD_EXAMPLES=ON -DSD_BUILD_SHARED_LIBS=OFF -DGPU_TARGETS=gfx1031 -DAMDGPU_TARGETS=gfx1031 -DCMAKE_HIP_ARCHITECTURES=gfx1031 "-DCMAKE_HIP_COMPILER_ROCM_ROOT=$rp" "-DCMAKE_PREFIX_PATH=$rp" -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++ -DCMAKE_BUILD_TYPE=Release "-DCMAKE_HIP_COMPILER=$rp/lib/llvm/bin/clang++.exe"
cmake --build $build --target sd-server sd-cli --parallel ([Environment]::ProcessorCount)
python -B scripts/build-media.py
python -B scripts/build-tinyasr.py
$env:PATH=$oldPath
$env:CFLAGS=$null
$env:CXXFLAGS=$null
python -B scripts/stage-diffusion.py $rocm
foreach ($dir in "diffusion","atomic/bin"){node scripts/vc-runtime.mjs --copy "target/release/$dir" --arch x64}
foreach ($output in 'target/release','apps/desktop/resources/bin') {
    $dir=Join-Path $PWD "$output/diffusion"
    if (!(Test-Path -LiteralPath $dir)) { continue }
    if ((Get-Item -LiteralPath $dir).LinkType) { throw 'Unexpected staging link' }
    foreach ($name in 'media/audio/model_specs/yue2.json','listen.py','LICENSE.whisper-net',
            'whisper-vulkan/whisper.dll','whisper-vulkan/ggml-base-whisper.dll','whisper-vulkan/ggml-whisper.dll',
            'whisper-vulkan/ggml-cpu-whisper.dll','whisper-vulkan/ggml-vulkan-whisper.dll') {
        $stale=Join-Path $dir $name
        if ((Test-Path -LiteralPath $stale -PathType Leaf) -and !(Get-Item -LiteralPath (Split-Path $stale)).LinkType) {
            Remove-Item -LiteralPath $stale
        }
    }
}
python -B scripts/archive-gfx1031.py
$bin="$PWD\apps\desktop\resources\bin"
New-Item -Path $bin -ItemType Directory -Force | Out-Null
foreach($part in 'atomic','diffusion','.kpack'){
    $from="$PWD\target\release\$part"
    if(!(Test-Path -LiteralPath $from)){throw "Missing $part"}
    Copy-Item -LiteralPath $from -Destination $bin -Recurse -Force
}
Copy-Item -LiteralPath 'apps/desktop/diffusion/online_media.py' -Destination $bin -Force
Copy-Item -LiteralPath 'apps/desktop/src/atomic/LICENSE.atomic-chat' -Destination "$bin\LICENSE.atomic-chat" -Force
if (!$Pinned) {
    if (Compare-Object $reviewed (Get-UpstreamSnapshot)) { throw 'Upstream PR heads changed during the build. Review the changes before packaging.' }
    python -B patches/export.py --check
}
$env:NEKKO_SETUP_VERSION=$Version
$env:CSC_IDENTITY_AUTO_DISCOVERY='false'
Push-Location apps/desktop
try {
    & ..\..\node_modules\.bin\electron-builder.cmd --win nsis --x64 --publish never "-c.extraMetadata.version=$Version" "-c.buildNumber=$revision" "-c.buildVersion=$baseVersion.$revision" "-c.electronDist=../../node_modules/electron/dist" "-c.nsis.runAfterFinish=false"
    if($LASTEXITCODE){throw 'electron-builder failed'}
} finally {Pop-Location}
