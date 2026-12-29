$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
try {
 $secure=Read-Host 'Paste your dedicated BotFather token (hidden)' -AsSecureString
 $token=[Net.NetworkCredential]::new('',$secure).Password
 if ($token -notmatch '^\d+:[\w-]+$'){throw 'Invalid'}
 $code=[guid]::NewGuid().ToString('N').Substring(0,10)
 Read-Host "Send /start $code to your bot in a PRIVATE Telegram chat, then press Enter here"
 $updates=(Invoke-RestMethod "https://api.telegram.org/bot$token/getUpdates").result
 $msg=$updates.message | Where-Object {$_.chat.type -eq 'private' -and $_.text -eq "/start $code"} | Select-Object -Last 1
 if(!$msg){throw 'Pairing failed'}
 ConvertTo-SecureString "$token|$($msg.chat.id)" -AsPlainText -Force | ConvertFrom-SecureString | Set-Content telegram.key
 Write-Host 'Paired. Check Telegram after the next minute.'
} catch {Write-Host 'Pairing failed. Check token and private message and try again.'}
Read-Host 'Press Enter to close'
