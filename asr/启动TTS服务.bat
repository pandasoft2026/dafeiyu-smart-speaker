@echo off
chcp 65001 >nul
rem 音箱的语音合成服务（大肥鱼/梁圣两套音色都从这里出）
rem
rem 音箱本身跑不了中文 TTS，所以把它放在电脑上：音箱的界面通过
rem http://192.168.137.1:8900/tts 来取音频。这个进程不开，音箱就只会
rem 在屏幕上显示文字、不出声。
rem
rem 平时它是开着的。如果哪天音箱突然"只显示不出声"，双击这个文件就行。
rem 窗口别关，关掉服务就停了。

cd /d "%~dp0"
echo 正在启动语音合成服务，端口 8900……
echo 这个窗口不要关，最小化即可。
echo.
"C:\Users\zlw\.workbuddy\binaries\python\envs\default\Scripts\python.exe" tts_server.py

pause
