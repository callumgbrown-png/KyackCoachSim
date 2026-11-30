# Start the 24/7 live stream: the supervisor runs dashboard.py and live.py and restarts them if they stop.
#
#   .\start_stream.ps1                          real league (resumes the newest runs\live-*.json)
#   .\start_stream.ps1 --demo --week-seconds 5  no AI calls
#   .\start_stream.ps1 --check                  show what would run, start nothing
#
# Any options are passed on to supervisor.py. Ctrl+C stops everything.

Set-Location -LiteralPath $PSScriptRoot
python supervisor.py @args

# --- Optional: start it automatically when you log on (Windows Task Scheduler) ---------------------
# Not done for you. To set it up, open PowerShell in this folder and run the lines below once
# (remove the leading "# "). The task runs only while you are logged on, as you, without admin rights.
#
# $action  = New-ScheduledTaskAction -Execute "powershell.exe" `
#              -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PWD\start_stream.ps1`"" `
#              -WorkingDirectory "$PWD"
# $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
# $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
#              -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
# Register-ScheduledTask -TaskName "KayakLeagueStream" -Action $action -Trigger $trigger -Settings $settings `
#              -Description "Kayak league live stream supervisor"
#
# To check it:   Get-ScheduledTask -TaskName "KayakLeagueStream"
# To remove it:  Unregister-ScheduledTask -TaskName "KayakLeagueStream" -Confirm:$false
