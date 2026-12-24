$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
$os=Get-CimInstance Win32_OperatingSystem
$computer=Get-CimInstance Win32_ComputerSystem
$docker=Get-Command docker.exe -ErrorAction SilentlyContinue
if(!$docker -and (Test-Path 'C:\Program Files\Docker\Docker\resources\bin\docker.exe')){$docker=Get-Item 'C:\Program Files\Docker\Docker\resources\bin\docker.exe'}
$path=if($docker){if($docker.Source){$docker.Source}else{$docker.FullName}}else{$null}
$ready=$false;$engine=$null
if($path){$engine=& $path info --format '{{.OSType}}' 2>$null;$ready=($LASTEXITCODE-eq 0 -and "$engine".Trim()-eq 'linux')}
[ordered]@{
 Windows=$os.Caption;Build=$os.BuildNumber;Architecture=$os.OSArchitecture
 MemoryGB=[Math]::Round($os.TotalVisibleMemorySize/1MB,1)
 HypervisorPresent=$computer.HypervisorPresent
 DockerPath=$path;DockerLinuxReady=$ready
 NextStep=if($ready){'环境可用，不必重装；继续启动课程。'}else{'打开Docker Desktop后再检查。尚未安装时按先读我操作；不自动重启或停止其他项目。'}
}|ConvertTo-Json -Depth 4
