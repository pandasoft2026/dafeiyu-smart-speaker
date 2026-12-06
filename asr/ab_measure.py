# -*- coding: utf-8 -*-
"""A/B 测试：测量从 wake 开闸到 turn 事件的耗时。
用法: python ab_measure.py <标签> <轮数>
稳健解析：只统计播放时刻之后出现的 wake 开闸 → turn 事件。"""
import sys, time, subprocess, threading, urllib.request, json, re
import winsound

ROOT = "D:/workbuddy/2026-11-19-10-59-25"
ADB = ROOT + "/tools/platform-tools/adb.exe"
PEAK = "http://127.0.0.1:18899/api/peak"
LOG = "/data/local/tmp/voicebot/svc.log"
WAV = ROOT + "/sapi_cmd_0.wav"

def adb(args, timeout=30):
    # 沙箱会在每次 Bash 调用结束杀 adb daemon，必须用 adbx.sh 单次调用内
    # connect + 操作，否则直连 adb 拿不到数据。
    shell_cmd = " ".join(args)
    r = subprocess.run(["bash", ROOT + "/tools/adbx.sh", "sh", shell_cmd],
                       capture_output=True, text=True, timeout=timeout, cwd=ROOT)
    return r.stdout.strip() + r.stderr.strip()

def peak():
    try:
        with urllib.request.urlopen(PEAK, timeout=3) as r:
            return json.loads(r.read().decode()).get("peak", 0)
    except Exception:
        return -1

def play():
    samples = []; stop = [False]
    def sampler():
        while not stop[0]:
            samples.append(peak()); time.sleep(0.1)
    t = threading.Thread(target=sampler); t.start()
    winsound.PlaySound(WAV, winsound.SND_FILENAME)
    time.sleep(0.3); stop[0] = True; t.join()
    return max(samples) if samples else 0

def get_log():
    return adb(["su -c 'tail -80 %s'" % LOG]).splitlines()

def sec(t):
    h, m, s = map(int, t.split(':')); return h*3600+m*60+s

def parse_since(lines, play_ts):
    """从 play_ts 之后找第一个 wake 开闸和随后的 turn 事件"""
    pat = re.compile(r'^(\d\d:\d\d:\d\d)')
    gate = None; turn = None; q = None
    base = sec(play_ts)
    for ln in lines:
        m = pat.match(ln)
        if not m: continue
        ts = m.group(1)
        tsec = sec(ts)
        if tsec < base - 1 or tsec > base + 40:   # 只看本轮时间窗
            continue
        if 'wake 开闸' in ln and gate is None:
            gate = ts
        if "event {'type': 'turn'" in ln and gate is not None:
            turn = ts
            mm = re.search(r"'q': '([^']*)'", ln)
            q = mm.group(1) if mm else ''
            break
    if gate and turn:
        d = sec(turn) - sec(gate)
        if d < 0: d += 86400
        return d, q, gate, turn
    return None

label = sys.argv[1] if len(sys.argv) > 1 else "run"
n_rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 5
results = []
for i in range(n_rounds):
    play_ts = time.strftime("%H:%M:%S")
    mx = play()
    time.sleep(22)
    r = parse_since(get_log(), play_ts)
    results.append(r)
    print("[%s #%d] 峰值=%d -> %s q=%s (gate=%s turn=%s)" % (
        label, i+1, mx,
        ("%ds" % r[0]) if r else "N/A",
        r[1] if r else "?",
        r[2] if r else "?", r[3] if r else "?"))

valid = [r for r in results if r]
if valid:
    ds = sorted(r[0] for r in valid)
    mid = len(ds)//2
    med = ds[mid] if len(ds)%2 else (ds[mid-1]+ds[mid])/2
    print("\n%s 汇总: 中位数=%ss 范围=%d~%ds (n=%d/%d)" % (
        label, med, ds[0], ds[-1], len(valid), len(results)))
    print("问题文本:", [r[1] for r in valid])
else:
    print("\n%s 无有效数据" % label)
