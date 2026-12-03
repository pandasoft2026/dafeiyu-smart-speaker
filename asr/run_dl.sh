#!/system/bin/sh
cd /data/local/tmp/voicebot
exec sh py.sh stream_dl.py > /data/local/tmp/dl.log 2>&1
