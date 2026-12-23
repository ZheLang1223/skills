---
name: colab-hf-to-gdrive
description: >-
  Download open-source model weights (such as Hugging Face repositories) directly
  to Google Drive via Google Colab without using local PC disk or bandwidth.
  Use when the user asks to transfer, mirror, archive, or download large
  open-source models, multi-shard safetensors, or quantized GGUF repositories
  to Google Drive.
---

# colab-hf-to-gdrive

Transfer open-source model repositories from Hugging Face to Google Drive through Google Colab without consuming local disk or model-download bandwidth.

Reusable shell and Python templates live in [colab-commands.md](./references/colab-commands.md).

## Directory Convention

- Target layout: `/content/drive/MyDrive/models/<org>/<model>/`
- Index file: `/content/drive/MyDrive/models/README.md` (record repo ID, recursive file count, total size, and completion date)
- Local temporary staging directory on the Colab VM: `/content/hf_tmp/` (delete each shard immediately after copying to `/content/drive`)

## Standard SOP

1. **Preflight repo metadata and capacity**
   - Query the repository with `files_metadata=True` using the preflight snippet in [colab-commands.md](./references/colab-commands.md).
   - Inspect four numbers: total file count, total size, largest single file, and size breakdown by subdirectory/quantization tier.
   - Check both capacity limits before starting:
     - **Google Drive free quota** must fit the selected target subset.
     - **Colab VM local disk** (commonly `~226G`) must fit the largest single shard plus headroom (e.g., shard size `+ 7 GB`).
   - If the repository bundles multiple quantization tiers or optional subdirectories, present the breakdown and confirm which subset the user wants before downloading.

2. **Prepare Colab runtime and mount Google Drive**
   - Use a CPU runtime for download-only jobs to avoid wasting GPU quota.
   - Mount Drive at `/content/drive` (if OAuth consent appears in the browser, let the user approve it directly).
   - Keep track of the active VM hostname/ID so browser reconnects stay attached to the same session.

3. **Download single-stream and copy sequentially via Drive FUSE**
   - Download **one file at a time** into `/content/hf_tmp/` via `hf_hub_download`, then copy it into `/content/drive/MyDrive/models/<org>/<model>/`.
   - Skip files that already exist in Drive with the expected size to keep runs resumable.
   - **Space gate**: before copying a shard to `/content/drive`, verify `free_gb >= shard_gb + 7`. If insufficient, poll every 60 seconds until background Drive FUSE flushing frees enough cache space.
   - **Immediate cleanup**: delete the local temp file right after the copy into `/content/drive` succeeds so multiple large shards never pile up on the VM disk.

4. **Monitor with minimal overhead**
   - Report progress concisely on the user's requested cadence using only four signals (snippet in [colab-commands.md](./references/colab-commands.md)):
     1. Running status and last lines of the upload log
     2. `df -h /` (used/free VM disk)
     3. Active shard size on Drive FUSE
     4. 5-second `eth0` `RX / TX` throughput in MB/s

5. **Verify, flush completely, and close cleanly**
   - Treat **"copy to mount finished"** and **"upload to Drive cloud finished"** as two separate milestones.
   - Confirm the script log reports completion with zero errors.
   - Verify completeness recursively with `find <target_dir> -type f | wc -l` (compare against the expected file count from Step 1).
   - Wait for background Drive FUSE flushing to finish until **both** conditions hold:
     - `df -h /` shows the FUSE write cache has been evicted (root usage back to baseline)
     - 5-second `eth0` `TX` is `~0.00 MB/s`
   - Remove `.cache` / temporary folders, update `/content/drive/MyDrive/models/README.md`, run `sync`, wait a few seconds, and confirm `TX=0.00 MB/s`.
   - Save the Colab notebook, cancel any progress-check timer, and **disconnect and delete the runtime**.

## Common Pitfalls & Mitigations

1. **Multi-tier or oversized repositories exceeding storage limits**
   - *General issue*: Model repos often bundle many quantization precisions or optional directories in one repo, exceeding Drive quota or the Colab VM disk.
   - *Mitigation*: Always inspect subdirectory totals and max single-file size in Step 1 before downloading anything.
   - *Session example*: `unsloth/DeepSeek-V4.1-Flash-1214-GGUF` totaled `5.48 TB` across 98 files with a `366.22 GB` largest file, exceeding both the `5 TB` Drive quota and Colab's `226G` disk.

2. **Over-parallelizing downloads or Drive REST API uploads**
   - *General issue*: High concurrency can trigger backend contention or API quota throttling, resulting in slower throughput than sequential transfer.
   - *Mitigation*: Default to single-stream downloads. If Google Drive REST API uploads throttle heavily, switch to copying directly into the mounted `/content/drive` FUSE path.
   - *Session example*: 4-way `hf_hub_download` on `huggingface_hub 2.8.0` Xet contended at `~20 MB/s` (single-stream burst `50–185 MB/s`). Drive REST API v3 throttled after `~240 GB` from `63.8 MB/s` down to `0.61 MB/s` and `0.11 MB/s`, whereas `/content/drive` FUSE sustained `22–24 MB/s` (bursts up to `47.74 MB/s`).

3. **Temp staging and Drive FUSE cache exhausting the same VM disk**
   - *General issue*: Colab's `/content/drive` buffers writes on the same root filesystem as `/content/hf_tmp/`. Holding a completed large temp file plus a partial FUSE write can trigger `ENOSPC`.
   - *Mitigation*: Enforce the space gate before copying. If disk usage nears full, delete **only the partial file inside `/content/drive`**, keep the completed local temp file, and wait for prior FUSE cache to flush before retrying the copy.
   - *Session example*: While copying a `94.56 GB` shard, free space dropped to `5.3G`; removing the `32G` partial target in `/content/drive` while keeping the finished `95G` file in `/content/hf_tmp_ds/` preserved the download and completed cleanly once space rose to `131.1 GB`.

4. **Mistaking browser disconnects for dead cloud jobs**
   - *General issue*: Local proxy or network hiccups can show `ERR_TIMED_OUT` / `ERR_CONNECTION_CLOSED` in the browser tab while the Colab VM keeps running uninterrupted.
   - *Mitigation*: Reload the tab once to reattach to the same VM and check logs/processes before restarting scripts or deleting temp files.

5. **Under-counting files with top-level directory listings**
   - *General issue*: `ls -1A | wc -l` misses files inside nested subdirectories.
   - *Mitigation*: Always verify completeness with `find <target_dir> -type f | wc -l`.
   - *Session example*: `DeepSeek-V4.1-Flash-1214` showed `59` top-level entries, while recursive `find -type f` confirmed all `85` files.

6. **Disconnecting Colab before background FUSE flush finishes**
   - *General issue*: Closing the runtime right after `shutil.copyfile` or script exit can discard large files still sitting in the VM's local FUSE write cache.
   - *Mitigation*: Never disconnect until both `df -h /` cache eviction and `eth0 TX ≈ 0.00 MB/s` are confirmed.
   - *Session example*: After the final `94.56 GB` shard finished copying into `/content/drive`, background FUSE continued uploading for ~85 minutes until root usage dropped from `95G` to `191M` and `TX` reached `0.00 MB/s`.
