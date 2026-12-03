#!/system/bin/sh
cd /data/local/tmp/voicebot
exec sh py.sh resume_model_download.py > /data/local/tmp/model_dl.log 2>&1
