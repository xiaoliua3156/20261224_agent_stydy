param([Parameter(Mandatory=$true)][string]$ResourceDirectory,[int]$AppPort=18323,[int]$DbPort=13323,[string]$ProjectName='xiaozhe-text2sql-course')
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$course=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$resources=(Resolve-Path -LiteralPath $ResourceDirectory).Path
$docker=(Get-Command docker.exe -ErrorAction SilentlyContinue).Source
if(!$docker){$docker='C:\Program Files\Docker\Docker\resources\bin\docker.exe'}
if(!(Test-Path -LiteralPath $docker)){throw '未找到Docker Desktop。请先按环境准备包说明安装。'}
function Invoke-CourseDocker {
 $savedPreference=$ErrorActionPreference
 $ErrorActionPreference='Continue'
 try { & $docker @args; $script:DockerExit=$LASTEXITCODE }
 finally { $ErrorActionPreference=$savedPreference }
}
$kind=Invoke-CourseDocker info --format '{{.OSType}}' 2>$null
if($DockerExit-ne 0 -or "$kind".Trim()-ne 'linux'){throw '请先打开Docker Desktop，等待Linux容器后端就绪，再重新运行。不要重装或停止其他服务。'}
$overlay=Join-Path $course 'compose.experience.local.yaml'
@"
services:
  app:
    image: xiaozhe-text2sql-windows:20261107
    ports: !override ["127.0.0.1:${AppPort}:8080"]
  db:
    image: xiaozhe-text2sql-bundle/mysql:8.0
    ports: !override ["127.0.0.1:${DbPort}:3306"]
  redis:
    image: xiaozhe-text2sql-bundle/redis:7.4-alpine
"@ | Set-Content -LiteralPath $overlay -Encoding UTF8
$argsCompose=@('compose','-p',$ProjectName,'-f',(Join-Path $course 'compose.yaml'),'-f',$overlay)
$appId=Invoke-CourseDocker @argsCompose ps -q app
if($appId){
 $labels=(Invoke-CourseDocker inspect --format '{{json .Config.Labels}}' $appId|ConvertFrom-Json)
 $work=$labels.'com.docker.compose.project.working_dir'
 if([IO.Path]::GetFullPath($work)-ne [IO.Path]::GetFullPath($course)){throw '同名课程实例来自另一目录，请让导学助手定位，不自动替换。'}
 try{$ok=(Invoke-RestMethod "http://127.0.0.1:$AppPort/health" -TimeoutSec 5).status-eq 'ok'}catch{$ok=$false}
 if($ok){Write-Host "本目录的课程已运行，无需重复启动：http://localhost:$AppPort/";exit 0}
 throw '本目录已有实例但尚未健康，请让导学助手检查日志；本脚本不会自动重建它。'
}
foreach($port in @($AppPort,$DbPort)){
 if(Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue){throw "端口$port已被占用。让导学助手定位占用者，或用-AppPort/-DbPort选择空闲端口；不要停止其他项目。"}
}
$manifest=Get-Content -LiteralPath (Join-Path $resources 'runtime-images.json') -Raw -Encoding UTF8|ConvertFrom-Json
$load=$false
foreach($item in $manifest){
 $id=Invoke-CourseDocker image inspect --format '{{.Id}}' $item.shipping_tag 2>$null
 if($DockerExit-ne 0 -or "$id".Trim()-ne $item.id){$load=$true}
}
if($load){
 $tar=Join-Path $resources 'runtime-linux-amd64.tar'
 $expected=(Get-Content -LiteralPath (Join-Path $resources 'runtime-sha256.txt') -Raw).Trim()
 if((Get-FileHash -LiteralPath $tar -Algorithm SHA256).Hash.ToLowerInvariant()-ne $expected){throw '镜像文件校验失败，请重新解压或下载，不能继续导入。'}
 Invoke-CourseDocker load -i $tar
 if($DockerExit-ne 0){throw '镜像导入失败，请保留报错交给导学助手。'}
}
$envFile=Join-Path $course '.env'
if(!$env:SILICONFLOW_API_KEY -and !(Test-Path -LiteralPath $envFile)){
 $secure=Read-Host '输入硅基流动API Key（不回显，也不写入文件）' -AsSecureString
 $ptr=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
 try{$env:SILICONFLOW_API_KEY=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)}finally{[Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)}
 if(!$env:SILICONFLOW_API_KEY){throw '未配置API Key。'}
}
Push-Location -LiteralPath $course
try{
 Invoke-CourseDocker @argsCompose up -d --no-build --pull never --wait
 if($DockerExit-ne 0){throw '课程启动失败，请保留日志，不要删除其他项目容器。'}
 $ready=$false
 for($i=0;$i-lt 90;$i++){
  try{if((Invoke-RestMethod "http://127.0.0.1:$AppPort/health" -TimeoutSec 3).status-eq 'ok'){$ready=$true;break}}catch{}
  Start-Sleep -Seconds 2
 }
 if(!$ready){throw '应用暂未就绪，请让导学助手检查app日志。'}
 Write-Host "课程已启动：http://localhost:$AppPort/"
 Write-Host '先问明确问题，核对确认卡后再执行查询。金额单位：分。'
}finally{Pop-Location}
