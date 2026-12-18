<div align="center">

# DeepSeek-DGXSpark-NB

**4× NVIDIA DGX Spark (`GB10`, `sm_121a`) Pure TP=4 Championship Blueprint for `DeepSeek-V4.1-Flash`**

*1M Native Context · `0-ULP / BINV=1` Lossless · 16× 200GbE Switchless RoCEv2 Ring4 · Release `1218`*

[![Cluster](https://img.shields.io/badge/Cluster-4×_DGX_Spark_GB10_(512GB)-76B900?style=flat-square&logo=nvidia&logoColor=white)](https://www.nvidia.com/)
[![Engine](https://img.shields.io/badge/Engine-ds41--fast_v0.7.8_+_CUDA_13.5.79-0066CC?style=flat-square)](https://github.com/knapcio/ds41-fast)
[![Fabric](https://img.shields.io/badge/RoCEv2-16×_200GbE_Ring4_(MRRS_4096B)-FF6B35?style=flat-square)](https://github.com/christopherowen/dgx-spark-networking)
[![Concurrency](https://img.shields.io/badge/C%3D8_%2F_C%3D32-379.0_%2F_618.1_tok%2Fs-8E24AA?style=flat-square)](#1-leaderboard-showdown-sparkmodelbench-tp4-512gb)
[![Certified](https://img.shields.io/badge/Cert-523K_Needle_100%25_%7C_0%2F16_RDMA_Errs-00C853?style=flat-square)](#2-production-certification-intelligence-multi-agent-4×131k--anti-livelock)
[![Release](https://img.shields.io/badge/Release-1218-3B82F6?style=flat-square)](https://github.com/ZackO2o/DeepSeek-DGXSpark-NB/releases/tag/1218)
[![License](https://img.shields.io/badge/License-MIT-3B82F6?style=flat-square)](LICENSE)

**English** · [简体中文](README_ZH.md)

[Overview Graphic](#championship-overview) · [Dual-Profile `ultra8+` Switch](#dual-profile-one-click-switch-ultra8-vs-max64) · [Leaderboard](#1-leaderboard-showdown-sparkmodelbench-tp4-512gb) · [Certification](#2-production-certification-intelligence-multi-agent-4×131k--anti-livelock) · [Architecture](#architecture--optimization-stack) · [Quickstart](#quickstart-deployment) · [Tuning Notes](docs/TUNING_NOTES.md)

</div>

---

## Championship Overview

<p align="center">
  <img src="assets/championship-overview.png" alt="DeepSeek-DGXSpark-NB Release 1218 Championship Overview" width="100%" />
</p>

| Headline Metric | Verified Result (`Release 1218`) | Advantage vs Competition |
| :--- | :--- | :--- |
| **32-User Concurrency (`C=32`)** | **`618.13 tok/s`** (`20.6 tok/s`/user · `32/32`) | **`+60.1%`** vs `ds41-fast v0.7.8` README (`386.2`) · **`+16.9%`** from `SpecMem + MRRS 4096B` |
| **8-User Concurrency (`C=8`)** | **`379.04 tok/s`** (`50.7 tok/s`/user · `8/8`) | **`+42.4%`** vs SparkModelBench #1 `Flare v0.7.5` (`266.14`) · **`+76.2%`** vs `spark-ds41f` |
| **Prose Decode (`T=1.0`)** | **`82.47 tok/s`** *(peak **`83.33`**)* | **`+7.9% ~ +9.2%`** vs SparkModelBench #1 `Flare v0.7.5` (`76.42`) |
| **Code Decode (`T=0.0` / `T=1.0`)** | **`128.91`** *(peak **`130.09`**)* / **`124.62`** *(peak **`127.16`**)* | Matches & peaks above #1 `Flare` (`124.82`) · **`+43.1%`** vs `spark-ds41f` (`90.1`) |
| **Staggered C4 (`16K, 400 out`)** | **`14.50 s`** *(`14.35 s` @ `2400 MHz`)* | **`10.3% ~ 11.2%` faster** than #1 `Flare` (`16.16 s`) |
| **64K Cold Prefill (`sparkDash`)** | **`15,645 tok/s`** (`TTFT 4.278 s`) | Matches official `Driver 595` (`4.27 s`) while staying risk-free on stock **`Driver 580`** |
| **Multi-Session `4×131K` Needle** | **`523,474` active tokens · `4/4 PASS` · `0` leaks** | Turn-2 prefix reuse TTFT drops `41.5–45.6 s →` **`0.21–0.44 s`** (**`100×–204×`** speedup) |
| **24/7 Stability & Fabric** | **`60–65 W` · `76–84°C`** · **`0 / 16` RDMA errors** | Zero thermal throttle · Zero crashes after UEFI `0ACUM028` EC/SoC/PD firmware cure |

---

## Dual-Profile One-Click Switch (`ultra8+` vs `max64`)

Built-in profile switcher [`scripts/switch-profile.sh`](scripts/switch-profile.sh) lets you flip cleanly between **8-User Ultra-Performance (`ultra8`)** and **64-Slot High-Concurrency (`max64`)** in a single command (`./scripts/switch-profile.sh ultra8 | max64 | status`).

### Why `ultra8+` Unlocks Extra Performance (Verified by 7-Way Controlled A/B)
In the stock `max64` (`DS41_MAX_SLOTS=64`) configuration, `64` slots exceed the `BINV=1` `40 MiB` budget and silently **disable `HFD-1214` (L2-Resident Hippocampal Fast-Weights)**, while `12.58M` KV reserves `11.05 GiB/node`. By specializing for an 8-user team with **`16` slots = `8 active + 8 dedicated PREFIX_PARK hot slots`** (avoiding slot-eviction collapse when all 8 users talk concurrently!) and applying the minimal 2-constant patch ([`patches/ultra8-plus.patch`](patches/ultra8-plus.patch)):
- **Unlocks Full High-Rank `R=32` `HFD-1214`** across all `16/16` slots (`32.55 MiB`, `0 B RoCE`, `0-ULP` lossless)
- **Expands Engram Hot Cache from `16 → 20 GiB/node` (`80 GiB` / `275.5M` rows cluster-wide, ~39.5% RAM-resident)** while keeping **`8.39M` KV** (`8× 1M` or `16× 512K`) and **`~8.0–8.6 GiB` idle / `6.04–6.64 GiB` torture-min `MemAvailable`**
- **Enables `DS41_ENGRAM_DRAFT_PREFETCH_L14=1`** (hides L14 NVMe latency across `C=2..8` without saturating NVMe QD)

| Isolated A/B Benchmark (`T=0.0`, identical suite) | `max64` Baseline (`64` slots · `16G` Engram · `HFD OFF`) | **`ultra8+` (`Exp B`)** (`16` slots · `R=32` HFD · `20G` Engram · `L14_MULTI=1`) | Verified Gain |
| :--- | ---: | ---: | :---: |
| **`C=1` Cold Prose** | `95.83 tok/s` | **`101.50 tok/s`** | **`+5.9%`** |
| **`C=1` Warm Prose** | `96.63 tok/s` | **`102.63 tok/s`** | **`+6.2%`** |
| **`C=1` Code Generation** | `93.81 tok/s` | **`108.34 tok/s`** | **`+15.5%`** |
| **`C=8` Mixed Concurrent (Agg / User)** | `253.19` (`33.61`/u) | **`261.58 tok/s`** (`34.66`/u) | **`+3.3%`** |
| **`C=8` Turn-2 Multi-Turn Reuse** | `239.68` (`32.54`/u) | **`265.82 tok/s`** (`36.46`/u) | **`+10.9%`** |
| **`C=8` Concurrent Code (Agg / User)** | `293.81` (`39.22`/u) | **`315.78 tok/s`** (`42.64`/u) | **`+7.5%`** |
| **4-Node Min `MemAvailable` (718K KV Torture)** | `6,036–6,681 MiB` | **`6,041–6,644 MiB`** (`0/16` RDMA errs · `77–84°C`) | **2× Watchdog Floor** |

> **6-Suite `ultra8+` Production Torture Certification (100% PASS)**: Math/Code/Tool-Call `PASS` · `BINV=1` C=1 vs C=8 **`656/656` chars bit-exact** · 8-Agent × 3-Turn **`8/8` PASS (`0` leaks)** · **`8× 64K` (`507,560` active KV) Concurrent Needle `8/8` PASS (`31.8×–172.2×` Turn-2 reuse)** · **`4× 180K` (`718,404` active KV) `4/4` PASS** · **`342,830`-token Single Needle `PASS` (`14,727 tok/s`)** · `20×` TCP Abort Storm + `60s` continuous `C=8` soak **`88/88` OK (`0` errors, `280.0 tok/s` sustained)**.

---

## Benchmarks & Certification

### 1. Leaderboard Showdown (`SparkModelBench tp4-512gb / DeepSeek-V4.1-Flash`)

> All numbers are **real end-to-end measurements** on 4× DGX Spark hardware (zero extrapolation). Prefill uses the standard `sparkDash` 16-token overhead calibration (`89.0 ms` median); raw TTFT is shown in parentheses.

| Benchmark | **This Blueprint (`1218` · `2300 MHz`)** | **Peak (`2400 MHz`)** | #1 `Flare v0.7.5` | `ds41-fast v0.7.8` (`Driver 595`) | `spark-ds41f` (vLLM) | Delta vs #1 / vLLM |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **Code (`T=0.0`)** | **`128.91 tok/s`** | **`129.72`** *(pk `130.09`)* | — | — | `90.1` | **`+43.1%`** vs vLLM |
| **Code (`T=1.0`)** | **`124.62`** *(pk **`127.16`**)* | **`126.47 tok/s`** | `124.82` | — | — | **Beats #1 at peak/2400** |
| **Prose (`T=1.0`)** | **`82.47`** *(pk **`83.33`**)* | **`83.45 tok/s`** | `76.42` | `74.99` (`v0.7.4`) | — | **`+7.9% ~ +9.2%`** vs #1 |
| **Struct (`T=1.0`)** | **`102.48`** *(pk **`136.03`**)* | `100.83 tok/s` | — | — | — | **Strict JSON** |
| **Staggered C4** | **`14.50 s`** | **`14.35 s`** | `16.16 s` | `14.78 s` (`v0.7.4`) | — | **`-10.3% ~ -11.2%`** faster |
| **`C=4` Agg** | **`241.77 tok/s`** (`64.3`/u) | `235.57` | `184.05` | `175.4` (Prose) | — | **`+31.4%`** vs #1 |
| **`C=8` Agg** | **`379.04 tok/s`** (`50.7`/u) | `328.20` | `266.14` | `272.00` (`v0.7.4`) | `215.1` | **`+42.4%`** vs #1 |
| **`C=16` Agg** | **`475.87 tok/s`** (`31.5`/u) | **`480.03 tok/s`** | — | `344.2` (Prose) | `282.1` | **`+68.7%`** vs vLLM |
| **`C=32` Agg** | **`618.13 tok/s`** (`20.6`/u) | `515.38` | — | `386.2` (Prose) | — | **`+60.1%`** vs Official |
| **Prefill `8K`** | **`13,465`** (`697 ms`) | **`13,802`** (`683 ms`) | `14,319` | `13,547` (`705 ms`) | — | **Faster TTFT than v0.7.8** |
| **Prefill `16K`** | **`14,996`** (`1.182 s`) | **`15,337`** (`1.158 s`) | — | `14,814` (`1.21 s`) | — | **Beats v0.7.8** |
| **Prefill `32K`** | **`15,432`** (`2.212 s`) | `15,413` (`2.216 s`) | `15,586` | `15,308` (`2.24 s`) | — | **Beats v0.7.8** |
| **Prefill `64K`** | **`15,645`** (`4.278 s`) | `15,499` *(cold `15,960`)* | `16,139` | `15,714` (`4.27 s`) | — | **Drv 580 ≈ Drv 595** |
| **Prefill `128K`** | **`15,468`** (`8.563 s`) | `15,174` *(cold `15,805`)* | `16,089` | `15,690` (`8.45 s`) | `10,221` | **`+51.3%`** vs vLLM |
| **Prefill `256K`** | **`15,048`** (`17.51 s`) | `14,642` *(cold `15,345`)* | `15,900` | `15,277` (`17.26 s`) | — | **Zero throttle / crash** |

<details>
<summary><strong>Optimization Progression Table (Baseline → CUDA 13.5 → Release 1218)</strong></summary>

| Stage | Key Upgrades | Code (`T=0`) | Prose (`T=1`) | 64K Prefill | `C=8` Agg | `C=32` Agg |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **Baseline** | `ds41-fast v0.7.4` + `sparknet v0.7.0` + `CUDA 13.0` (`2200 MHz`) | `127.83` | `80.05 (T0)` | `15,148 (raw)` | `361.0` | `526.6` |
| **+ CUDA 13.5 + P41H** | `v0.7.8` + `sparknet v0.9.4` + `CUDA 13.5 / cuBLASLt 13.11` + `14G Engram` + `Corpus Suffix` | `128.25` | `82.03` | `15,404` | `366.8` | `528.7` |
| **+ Release `1218`** | **`+ PCIe MRRS 4096B` + `16G Engram (64G)` + `DS41_SPEC_MEM=1` + `IDLE_SPIN=2000` + `300–2300 MHz`** | **`128.91`** | **`82.47`** | **`15,645`** | **`379.04`** | **`618.13`** |

</details>

---

### 2. Production Certification (Intelligence, Multi-Agent, 4×131K & Anti-Livelock)

Verified end-to-end **under live concurrent traffic** to guarantee zero intelligence degradation, zero cross-tenant leakage, and immunity to slot-leak livelocks:

| Suite | Stress Scenario | Verified Result | Status |
| :--- | :--- | :--- | :---: |
| **Intelligence & Code** | Modular math, combinatorics, logic + live `exec` Python algorithm (`4` edge-case tests) + OpenAI Tool-Call JSON | Math/Logic **`3/3`** · Algorithm `exec` **`4/4`** (`104.6 tok/s`) · Tool-Call exact typed JSON | **PASS** |
| **`0-ULP / BINV=1`** | Identical prompt run solo vs concurrently with 4 active background requests (`T=0.0`) | **`937 / 937` characters 100% identical** | **PASS** |
| **8-Agent Multi-Turn** | 8 concurrent agents × 3 turns (`24` calls) with isolated secrets + Turn-2 tool injection + Turn-3 dual JSON recall | **`8/8`** complete · **`8/8`** exact dual recall · **`0/8`** cross-agent leaks | **PASS** |
| **`4×131K` Concurrent Needle** | **4 simultaneous `130.8K` sessions (`523,474` active tokens)** @ `15% / 40% / 65% / 85%` depth + Turn-2 reuse | Turn-1 **`4/4` PASS** · Turn-2 TTFT **`41.5–45.6 s → 0.21–0.44 s` (`100×–204×`)** · Turn-2 **`4/4` PASS** · **`0` leaks** | **PASS** |
| **`262K` Deep Needle** | `261,681`-token unique synthetic log haystack (`52%` depth) | **Exact PASS** (`18.45 s` TTFT, `14,183 tok/s` real-log cold prefill) | **PASS** |
| **Anti-Livelock Abort** | `20×` `24K` prompts hard-aborted via raw TCP close mid-prefill/decode → immediate `C=16` recovery | **`16/16` PASS in `3.64 s`** (`312.9 tok/s`), zero leaked slots, zero CPU spin | **PASS** |
| **4-Node Hardware Health** | Continuous monitoring across full torture suite | Peak **`77–82°C`** · **`61.8–65.3 W`** · Min `MemAvailable` **`6,036–6,681 MiB`** · **`0 / 16` RDMA errors** | **PASS** |

<details>
<summary><strong>Detailed 4×131K Concurrent Session & 4-Node Telemetry Breakdown</strong></summary>

| Session | Depth | Actual Tokens | Turn-1 Cold TTFT | Turn-1 Hit | Turn-2 Reuse TTFT | Turn-2 Hit | Leaks |
| :--- | :---: | ---: | ---: | :---: | ---: | :---: | :---: |
| **Session 0** | `15%` | `130,868` | `41.51 s` | **PASS** | **`0.34 s`** (`122×`) | **PASS** | `0` |
| **Session 1** | `40%` | `130,867` | `42.84 s` | **PASS** | **`0.21 s`** (`204×`) | **PASS** | `0` |
| **Session 2** | `65%` | `130,869` | `44.21 s` | **PASS** | **`0.44 s`** (`100×`) | **PASS** | `0` |
| **Session 3** | `85%` | `130,870` | `45.56 s` | **PASS** | **`0.43 s`** (`106×`) | **PASS** | `0` |
| **262K Single** | `52%` | `261,681` | `18.45 s` | **PASS** | — | — | `0` |

</details>

---

## Architecture & Optimization Stack

| Layer | Configuration | Why It Matters |
| :--- | :--- | :--- |
| **Inference Engine** | [`knapcio/ds41-fast`](https://github.com/knapcio/ds41-fast) **`v0.7.8 (1b24858)`** + 4-verb regex patch | Zero-Python C++20/CUDA + Rust binary; `0-ULP / BINV=1`; zero C++ exceptions in hot path |
| **CUDA & cuBLASLt** | Side-by-side **`CUDA 13.5.79`** + **`cuBLASLt 13.11.0.59`** on stock `Driver 580.178.04` | Immediate **`+1.6 tok/s`** Decode & Driver-595-grade prefill with zero kernel-module risk |
| **RDMA Fabric** | [`christopherowen/dgx-spark-networking`](https://github.com/christopherowen/dgx-spark-networking) **`v0.9.4 (6838c9b)`** | Switchless 16× 200GbE dual-rail Ring4 (`400G`/hop); wave-pipelined DirectMesh |
| **PCIe & NIC** | **`MaxReadReq = 4096 B`** on all 16 ConnectX-7 Gen5×4 functions + `IDLE_SPIN_MS=2000` | Fixes default `512 B` 8× PCIe read fragmentation; `0/16` RDMA errors |
| **KV & Engram** | **`12.58M` FP4 KV** (`12× 1M` contexts) + **`64 GiB` Engram** (`16 GiB`/node = `222.5M` rows) | Leaves **`6.0–6.7 GiB`** free RAM per node even under `524K` concurrent KV |
| **Lossless Speculation** | `DSpark INT4 (K=5..8)` + `78K ReadOnlyCorpusSuffixTree` + **`DS41_SPEC_MEM=1`** | Lifts `C=32` by **`+16.9%`** to **`618.13 tok/s`** while keeping `0-ULP` parity |
| **Hardware Firmware** | UEFI **`0ACUM028`** (`EC 0x03000d07`, `SoC 0x02009e0f`, `PD 0x00000519`) + **`300–2300 MHz`** | Permanently cures 2025 DGX Spark log-less power-offs; holds `76–84°C` zero throttle |

---

## Quickstart Deployment

### 1. Flash Official DGX Spark UEFI Firmware (Critical for 2025 Units)
```bash
fwupdmgr refresh --force && echo "n" | fwupdmgr update -y && reboot
# Upgrades BIOS 5.36_0ACUM018 -> 0ACUM028 | EC -> 0x03000d07 | SoC -> 0x02009e0f | PD -> 0x00000519
```

### 2. Install Side-by-Side `CUDA 13.5.79` & Compile `ds41-fast v0.7.8`
```bash
# Rank 0 (build toolchain):
apt-get update && apt-get install -y cuda-nvcc-13-5 cuda-cudart-dev-13-5 libcublas-dev-13-5
# Ranks 1..3 (runtime libs only):
apt-get update && apt-get install -y libcublas-13-5 cuda-cudart-13-5

git clone https://github.com/christopherowen/dgx-spark-networking.git /root/dgx-spark-networking && git -C /root/dgx-spark-networking checkout 6838c9b
git clone https://github.com/knapcio/ds41-fast.git /root/ds41-fast && git -C /root/ds41-fast checkout 1b24858
# Apply ultra8+ patch (4-verb regex + R=32 HFD-1214 40 MiB budget + 24 GiB Engram ceiling):
git -C /root/ds41-fast apply /path/to/patches/ultra8-plus.patch

cd /root/ds41-fast && make clean
NVCC=/usr/local/cuda-13.5/bin/nvcc SPARKNET_DIR=/root/dgx-spark-networking make lib-cuda -j "$(nproc)"
```

### 3. Build Corpus Suffix Tree (Bind to `rank0.ds41` `checkpoint_sha256`!)
```bash
CKPT_SHA=$(python3 -c 'f=open("/root/models/ds41-pack-tp4/rank0.ds41","rb"); f.seek(56); print(f.read(32).hex())')
python3 /root/ds41-fast/tools/build_corpus_suffix_p28b.py \
  --input your_corpus.jsonl --output /root/models/ds41-pack-tp4/ds41_corpus_suffix.bin \
  --max-nodes 78000 --tokenizer-sha256 "${CKPT_SHA}" --cv-eval
```

### 4. Persist `systemd` Tuning & Launch Cluster
```bash
# All 4 nodes (300-2300 MHz clock cap + ConnectX-7 PCIe MaxReadReq=4096B):
cp systemd/gpu-clock-lock.service systemd/roce-pcie-tune.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now gpu-clock-lock.service roce-pcie-tune.service

# Rank 0 (install profiles & one-click profile switcher):
mkdir -p /root/ds41-fast/profiles
cp configs/profiles/ultra8.conf.example /root/ds41-fast/profiles/ultra8.conf
cp configs/profiles/max64.conf.example  /root/ds41-fast/profiles/max64.conf
install -m 0755 scripts/switch-profile.sh /root/ds41-fast/scripts/switch-profile.sh
cp configs/nodes-ring4.example.json /root/ds41-fast/nodes-ring4.local.json
# Edit IPs in profiles/*.conf and nodes-ring4.local.json, then switch profile in one command:
/root/ds41-fast/scripts/switch-profile.sh ultra8   # or: max64 / status
install -m 0755 scripts/ds41-cluster-boot.sh /usr/local/bin/ds41-cluster-boot.sh
cp systemd/ds41-cluster.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now ds41-cluster.service

# Verify end-to-end:
python3 scripts/benchmark_cert_suite.py --base-url http://127.0.0.1:8199 --mode all
```

---

## Key Production Takeaways

Full forensic logs and rejected A/B experiments are in **[docs/TUNING_NOTES.md](docs/TUNING_NOTES.md)**:

1. **Always unlock ConnectX-7 `MaxReadReq = 4096 B`** — Default `512 B` splits RDMA reads into 8× PCIe transactions.
2. **Persist dynamic `300–2300 MHz` (`-lgc 300,2300`)** — Holds `76–84°C` zero throttle and beats heat-soaked `2400 MHz` on sustained `128K/256K` and `C=8..32`.
3. **Never skip UEFI `0ACUM028` EC/SoC/PD firmware updates** — Eliminates log-less hard power-offs on 2025 DGX Spark units.
4. **Skip proven GB10 regressions** — Keep OFF: `DS41_CDFP16_RS=1` (`-33%` prefill), `DS41_DSPARK_SVD_HEAD=1` (`3.1%` recall), `DS41_DSPARK_GUMBEL_1AG=1` (`-8%` decode), `DS41_C1_GPU_PIPELINE=1` (`-2.3 tok/s` prose), `DS41_MHC_SIDE_STREAM=3`, and unvalidated B2 adapters (`-0.0085` OOF `E[acc]`).

---

## Repository Layout & License

```text
.
├── assets/
│   ├── championship-overview.png          # High-DPI visual overview & benchmark chart (EN)
│   └── championship-overview-zh.png       # High-DPI visual overview & benchmark chart (ZH)
├── README.md / README_ZH.md               # Bilingual deployment guides (EN / ZH)
├── docs/TUNING_NOTES.md & _ZH.md          # Engineering deep dive & rejected-knob ledger
├── configs/                               # Sanitized cluster.conf, profiles (ultra8 / max64) & Ring4 templates
├── patches/ultra8-plus.patch              # Minimal 2-constant patch (R=32 HFD-1214 & 24G Engram ceiling)
├── systemd/                               # Persistent GPU clock, PCIe MRRS 4096B & auto-boot units
└── scripts/                               # switch-profile.sh, boot wrapper, 4-verb patch & cert suite
```

Released under **[MIT License](LICENSE)**. Upstream engines and weights ([`knapcio/ds41-fast`](https://github.com/knapcio/ds41-fast), [`christopherowen/dgx-spark-networking`](https://github.com/christopherowen/dgx-spark-networking), [`DeepSeek-V4.1-Flash`](https://huggingface.co/deepseek-ai)) retain their respective licenses.
