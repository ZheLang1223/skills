# Colab Helper Commands & Scripts

Reusable snippets for `colab-hf-to-gdrive`. Run inside a Google Colab cell or terminal.

## 1. Repository Metadata Preflight

Inspect total files, total size, largest file, and top-level directory breakdown before downloading:

```python
from collections import defaultdict
from huggingface_hub import HfApi

REPO_ID = "org/model-name"
api = HfApi()
info = api.repo_info(repo_id=REPO_ID, repo_type="model", files_metadata=True)

total = 0
largest = (0, "")
groups = defaultdict(int)
for s in info.siblings:
    sz = s.size or 0
    total += sz
    if sz > largest[0]:
        largest = (sz, s.rfilename)
    key = s.rfilename.split("/")[0] if "/" in s.rfilename else "(root)"
    groups[key] += sz

print(f"Files: {len(info.siblings)} | Total: {total/1e9:.2f} GB | Largest: {largest[0]/1e9:.2f} GB ({largest[1]})")
for k, v in sorted(groups.items(), key=lambda x: -x[1]):
    print(f"  {k}: {v/1e9:.2f} GB")
```

## 2. Sequential Single-Stream Download + Space-Gated FUSE Copy

Downloads one file at a time into `/content/hf_tmp`, waits until sufficient free space is available on `/`, copies into `/content/drive/MyDrive/models/<org>/<model>/`, and immediately deletes the local temp copy:

```python
import os
import shutil
import time
from huggingface_hub import HfApi, hf_hub_download

REPO_ID = "org/model-name"
DEST_ROOT = f"/content/drive/MyDrive/models/{REPO_ID}"
TMP_ROOT = "/content/hf_tmp"
LOG_PATH = "/content/hf_gdrive_sync.log"
ALLOW_PREFIXES = None  # e.g. ["UD-Q4_K_XL/"] to download a single tier
BUFFER_GB = 7.0

os.makedirs(DEST_ROOT, exist_ok=True)
os.makedirs(TMP_ROOT, exist_ok=True)

def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

def free_gb() -> float:
    return shutil.disk_usage("/").free / (1024 ** 3)

api = HfApi()
info = api.repo_info(repo_id=REPO_ID, repo_type="model", files_metadata=True)
files = [
    s for s in info.siblings
    if not ALLOW_PREFIXES or any(s.rfilename.startswith(p) for p in ALLOW_PREFIXES)
]
files.sort(key=lambda s: s.size or 0)  # small files first

for idx, s in enumerate(files, 1):
    rel = s.rfilename
    expected = s.size or 0
    dst = os.path.join(DEST_ROOT, rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)

    if os.path.exists(dst) and (expected == 0 or os.path.getsize(dst) == expected):
        log(f"SKIP [{idx}/{len(files)}] {rel} ({expected/1e9:.2f} GB)")
        continue

    need_gb = expected / (1024 ** 3) + BUFFER_GB
    while free_gb() < need_gb:
        log(f"WAIT SPACE [{idx}/{len(files)}]: free={free_gb():.1f}/{need_gb:.1f} GB")
        time.sleep(60)

    log(f"DL [{idx}/{len(files)}] {rel} ({expected/1e9:.2f} GB)")
    stage_dir = os.path.join(TMP_ROOT, f"f_{idx}")
    os.makedirs(stage_dir, exist_ok=True)
    local_path = hf_hub_download(
        repo_id=REPO_ID,
        filename=rel,
        local_dir=stage_dir,
    )

    while free_gb() < need_gb:
        log(f"WAIT FUSE FLUSH [{idx}/{len(files)}]: free={free_gb():.1f}/{need_gb:.1f} GB")
        time.sleep(60)

    t0 = time.time()
    shutil.copyfile(local_path, dst)
    shutil.rmtree(stage_dir, ignore_errors=True)
    log(f"COPIED [{idx}/{len(files)}] {rel} ({expected/1e9:.2f} GB) in {time.time()-t0:.1f}s | free={free_gb():.1f} GB")

log("ALL DONE (FUSE)! Keep Colab mounted until df -h / cache drops and eth0 TX ~ 0 MB/s.")
```

## 3. Minimal Health Check (Monitoring Tick)

```bash
echo "=== LOG ==="
tail -n 10 /content/hf_gdrive_sync.log
echo "=== DISK ==="
df -h / | tail -n 1
echo "=== NET 5s ==="
R1=$(cat /sys/class/net/eth0/statistics/rx_bytes)
T1=$(cat /sys/class/net/eth0/statistics/tx_bytes)
sleep 5
R2=$(cat /sys/class/net/eth0/statistics/rx_bytes)
T2=$(cat /sys/class/net/eth0/statistics/tx_bytes)
awk -v r1=$R1 -v r2=$R2 -v t1=$T1 -v t2=$T2 \
  'BEGIN{printf "RX=%.2f MB/s | TX=%.2f MB/s\n", (r2-r1)/5/1048576, (t2-t1)/5/1048576}'
```

## 4. Final Verification Before Disconnecting

```bash
TARGET="/content/drive/MyDrive/models/org/model-name"
echo "=== REC COUNT ==="
find "$TARGET" -type f | wc -l
echo "=== DISK ==="
df -h / | tail -n 1
echo "=== NET 5s ==="
R1=$(cat /sys/class/net/eth0/statistics/rx_bytes)
T1=$(cat /sys/class/net/eth0/statistics/tx_bytes)
sleep 5
R2=$(cat /sys/class/net/eth0/statistics/rx_bytes)
T2=$(cat /sys/class/net/eth0/statistics/tx_bytes)
awk -v r1=$R1 -v r2=$R2 -v t1=$T1 -v t2=$T2 \
  'BEGIN{printf "RX=%.2f MB/s | TX=%.2f MB/s\n", (r2-r1)/5/1048576, (t2-t1)/5/1048576}'
```

After updating `/content/drive/MyDrive/models/README.md`, run `sync`, wait 5 seconds, confirm `RX=0.00 MB/s | TX=0.00 MB/s`, save the notebook, and execute **Disconnect and delete runtime**.
