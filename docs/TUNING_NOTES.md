# Deep Engineering Notes & A/B Failure Ledger (`4× DGX Spark GB10`)

> **English** · [简体中文](TUNING_NOTES_ZH.md) · [Back to README](../README.md)

This document records the hardware root-cause forensics, low-level PCIe/RDMA/CUDA tuning discoveries, and **every empirically rejected knob** verified on our 4× NVIDIA DGX Spark (`sm_121a`) dual-rail Ring4 cluster running `ds41-fast v0.7.8`.

---

## 1. Root-Cause Cure for Abrupt Log-Less Power-Offs on 2025 DGX Spark Units

### Forensic Evidence
Early-production `NVIDIA_DGX_Spark` units suffered abrupt, zero-log hard power-offs under combined RoCEv2 + GPU load (no kernel panic, no OOM, no Xid). Continuous 0.5 s telemetry captured the exact failure moment at only **`75°C / 44.6 W`** — proving it was **not** thermal throttling or over-wattage, but an **Embedded Controller (EC) / USB-C PD transient protection trip** on 2025 factory firmware (`BIOS 5.36_0ACUM018`, `EC 0x03000508`, `SoC 0x02009b0b`, `USB-C PD 0x00000516`).

### Permanent Fix
Flashing all 3 official NVIDIA High-Urgency UEFI capsules via `fwupdmgr` on affected units completely eliminated the issue:
- **BIOS**: `5.36_0ACUM018 (08/06/2025)` → **`5.36_0ACUM028 (09/04/2026)`**
- **EC**: `0x03000508` → **`0x03000d07`**
- **SoC / UEFI / GPU FW**: `0x02009b0b` → **`0x02009e0f`**
- **USB-C PD**: `0x00000516` → **`0x00000519`**

> **Note (`fwupd 2.0.20`)**: `--no-reboot` is deprecated; use `echo "n" | fwupdmgr update -y` followed by a controlled node-by-node `reboot` (~7.5 min UEFI flash).

---

## 2. Dynamic GPU Clock Sweet Spot: `2200` vs `2300` vs `2400 MHz`

Never run desktop-chassis GB10 clusters completely unlocked (`-rgc`, `3003 MHz`) on sustained 256K prefills. Empirical comparison across identical torture suites:

| Clock Ceiling | Peak Power (4 Nodes) | Peak Temp (Head) | Sustained 64K / 128K Prefill | `C=8` / `C=32` Agg | Verdict |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `300–2200 MHz` | `53.7–58.1 W` | `84°C` (ultra-cool) | `15,404 / 15,370` | `366.8 / 528.7` | Ultra-quiet conservative lock |
| **`300–2300 MHz` *(Recommended)*** | **`59.9–65.3 W`** | **`81–84°C` (0 throttle)** | **`15,645 / 15,468`** | **`379.0 / 618.1`** | **Best sustained performance-per-watt** |
| `300–2400 MHz` | `67.8–72.5 W` | **`85°C` (thermal wall)** | Cold `15,960`, heat-soaked drops to `15,174` | `328.2 / 515.4` (heat-soaked) | Great for cold burst benchmarks; heat-soaks under continuous 256K |

---

## 3. ConnectX-7 PCIe `MaxReadReq = 512 B → 4096 B`

Inspecting all 16 ConnectX-7 200GbE functions (`0000:01:00.0/1`, `0002:01:00.0/1`, PCIe Gen5×4 `32GT/s`) via `lspci -vv` revealed every port defaulted to **`CAP_EXP+08 = 0x295f` (`MaxReadReq 512 bytes`)**.

Setting bits `[14:12]` to `101b` (`4096 bytes`) via `setpci -s $bdf CAP_EXP+08.w=5000:7000` (persisted in `systemd/roce-pcie-tune.service`) reduces PCIe read transaction overhead by **8×** on large RoCEv2 RDMA AllGather/ReduceScatter transfers, pairing with `SPARKNET_ROCE_IDLE_SPIN_MS=2000` and `0 / 16` RDMA errors.

---

## 4. Side-by-Side `CUDA 13.5.79 + cuBLASLt 13.11.0.59` on Stock Driver `580`

Rebuilding `libds41_fast.so` with `/usr/local/cuda-13.5/bin/nvcc` and pointing `DS41_CUDA_LIB_DIR=/usr/local/cuda-13.5/lib64` runs natively on Ubuntu's prebuilt `linux-modules-nvidia-580-open-7.0.0-1019-nvidia-64k` driver (`580.178.04`) with **zero driver replacement or DKMS risk**, yielding an immediate **`+1.6 tok/s`** Decode jump (`Code 127.83 → 129.40`, `Prose 80.05 → 81.67` at identical `2200 MHz`) and closing the 64K prefill TTFT gap to official `Driver 595` (`4.278 s` vs `4.27 s`).

---

## 5. Memory Ledger (`16 GiB` Engram + `12.58M` KV + `SpecMem` + `Corpus Suffix`)

- **Engram Hot Cache**: Raising `DS41_ENGRAM_CACHE_MIB` from `8192` → `14336` → **`16384` (engine ceiling)** caches `55,629,716` rows/node (`64 GiB` / `222.5M` rows cluster-wide, ~31% of the 203 GB Engram table). Even under simultaneous **`523,474` active KV tokens (`4× 131K`) + `262K` Needle**, minimum `MemAvailable` stayed **`6,036–6,681 MiB`** (`~2×` the `3,072 MiB` watchdog floor).
- **Pass 28B Corpus Suffix Tree SHA Pitfall**: `src/engine/14_c_api.cuh` validates `ds41_corpus_suffix.bin`'s header SHA-256 against `rank0.ds41`'s `checkpoint_sha256` (bytes `56..88`), NOT `tokenizer.json`. Passing `tokenizer.json`'s SHA causes silent fail-closed (`continuing with empty tree`).
- **Persistent Speculative Memory (`DS41_SPEC_MEM=1`)**: `1,048,576`-slot `O(1)` cross-request speculative memory (`< 5 µs`, `0-ULP` verified) persisted to NVMe with FIPS-180-4 SHA-256 integrity footer; combined with `PCIe MRRS 4096B` + `16G Engram`, lifted `C=32` from `528.7` → **`618.13 tok/s` (`+16.9%`)**.

---

## 6. Empirically Rejected Knobs (Do NOT Enable on This Stack)

Every knob below was A/B benchmarked on our 4× DGX Spark cluster and **provably degraded performance or recall**:

| Knob / Experiment | Measured Result on 4× DGX Spark Ring4 | Decision |
| :--- | :--- | :---: |
| `DS41_CDFP16_RS=1` + `DS41_W2_DIRECT_MR_CDFP16=1` | Tanked 64K prefill **`-33%`** (`15.3K → 10.3K`) due to codec overhead on 200G RoCE | **REJECTED** |
| `DS41_DSPARK_SVD_HEAD=1` (`rank-256` SVD) | `1214` LM head is high-rank (`S[255] = 14%` of `S[0]`); recall collapsed to `3.1%`, Decode crashed to `50 tok/s` | **REJECTED** *(Use `DS41_DSPARK_INT4_HEAD=1`)* |
| `DS41_DSPARK_GUMBEL_1AG=1` | Dropped Code `129.4 → 119.6 tok/s` (`-7.6%`) and Prose `81.7 → 76.2 tok/s` (`-6.7%`) | **REJECTED** |
| `DS41_C1_GPU_PIPELINE=1` | Blocked `K5 → K7/K8` draft promotion; hurt Prose `81.1 → 78.8 tok/s` | **REJECTED** |
| `DS41_MHC_SIDE_STREAM=3` | No gain over default `mode=1` | **Keep Default `1`** |
| Custom `B2 Adapter` (`train_p33b_b2_adapter.py` on 25 `T=1.0` episodes / 9,453 rows) | Strict 5-fold OOF `top1_acc` `72.42% → 72.25%`, `E[acc]@K=5` `-0.0085` (built-in DSpark calibration already fits `wob-l10-35` tightly) | **REJECTED (Data-Driven)** |
| `W1W3_M96 / W1W3_P16A / W2_L2PIN / DISCARD_L2` | Upstream GB10 silicon receipts confirm all 4 are slower on GB10 | **SKIPPED** |
| `DS41_CERT_HI4_LOW_M=1` | Tanked `C=1` Cold Prose **`-41%`** (`95.83 → 56.68 tok/s`) on GB10 | **REJECTED** |
| `DS41_SAM_CHAIN_MAX_B=4` or `8` | Graph-shape thrashing at `C=8`: dropped `C=8` Mix `261.6 → 242.9–247.1 tok/s` | **REJECTED** *(Keep default `2`)* |
| `Engram 22–24 GiB` (`6.29M` KV) vs `20 GiB` (`8.39M` KV) | `22–24 GiB` drops idle `MemAvailable` to `5.6–5.9 GiB` without beating `20 GiB` (`7.99–8.57 GiB` idle) on `C=1` or `C=8` Code | **20 GiB Sweet Spot Selected** |
