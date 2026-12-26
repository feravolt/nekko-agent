#Requires -Version 7.4
[CmdletBinding()]
param(
    [string]$Tools=$env:NEKKO_BUILD_TOOLS,
    [Parameter(Mandatory)][ValidatePattern('^\d+\.\d+\.\d+$')][string]$Version,
    [switch]$Pinned
)
$ErrorActionPreference='Stop'
$PSNativeCommandUseErrorActionPreference=$true
Set-Location (Resolve-Path (Join-Path $PSScriptRoot '..'))
if (!$IsWindows -or !$Tools) { throw 'Specify -Tools for the Windows x64 toolchain' }
$kit=(Resolve-Path -LiteralPath $Tools).Path
New-Item .scratch -ItemType Directory -Force | Out-Null
function Get-SourceRevision([string]$url, [string]$ref) {
    $tip=git ls-remote --exit-code $url $ref
    return ($tip -split '\s+')[0]
}
$atomicURL='https://github.com/AtomicBot-ai/atomic-engine.git'
$sdURL='https://github.com/leejet/stable-diffusion.cpp.git'
$atomicPin='7927c244c094e8220600f78cf256d6c2123bd852'
$sdPin='bebb0a4509292fc20014e7a8d1a980a65f442a07'
if (!$Pinned) {
    python -B scripts/refresh-kilo.py
    $main=Get-SourceRevision 'https://github.com/nekko-labs/nekko-agent.git' refs/heads/main
    $atomic=Get-SourceRevision $atomicURL refs/heads/main
    $sd=Get-SourceRevision $sdURL refs/heads/master
    Write-Host "Nekko $main | Atomic $atomic | sd.cpp $sd"
    if($atomic -ne $atomicPin -or $sd -ne $sdPin){throw 'Review engine changes and rebase patches before updating the source pins.'}
    if($main -ne (Get-Content -Raw patches/base-commit).Trim()){throw 'Review Nekko changes and refresh the patch base.'}
    # A squash merge preserves the tree but may drop upstream ancestry.
    git fetch --no-tags https://github.com/nekko-labs/nekko-agent.git $main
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
if((git -C vendor/atomic-engine rev-parse 'HEAD^{tree}') -ne 'b7e26f0fa8808494210018b49dee5e37b22ce79c'){throw 'Check the Atomic patch series'}
if((git -C vendor/stable-diffusion.cpp rev-parse 'HEAD^{tree}') -ne 'b6fed23919678eb2d0ac1ea6f374f7d2e6be6cff'){throw 'Check the diffusion checkout'}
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
$env:CARGO_BUILD_JOBS='8'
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
python -B vendor/atomic-engine/terminal/tools/hip/gfx1031.py --tools $kit --jobs 4
python -B vendor/atomic-engine/terminal/tools/hip/gfx1031.py --tools $kit --check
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
cmake --build $build --target sd-server sd-cli -j 3
python -B scripts/build-media.py
$env:PATH=$oldPath
$env:CFLAGS=$null
$env:CXXFLAGS=$null
python -B scripts/stage-diffusion.py $rocm
foreach ($dir in "diffusion","atomic/bin"){node scripts/vc-runtime.mjs --copy "target/release/$dir" --arch x64}
foreach ($output in 'target/release','apps/desktop/resources/bin') {
    $obsolete=Join-Path $output 'diffusion/media/audio/model_specs/yue2.json'
    if(Test-Path -LiteralPath $obsolete){Remove-Item -LiteralPath $obsolete -Force}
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
$env:NEKKO_SETUP_VERSION=$Version
$env:CSC_IDENTITY_AUTO_DISCOVERY='false'
Push-Location apps/desktop
try {
    & ..\..\node_modules\.bin\electron-builder.cmd --win nsis --x64 --publish never "-c.extraMetadata.version=$Version" "-c.electronDist=../../node_modules/electron/dist" "-c.nsis.runAfterFinish=false"
    if($LASTEXITCODE){throw 'electron-builder failed'}
} finally {Pop-Location}
