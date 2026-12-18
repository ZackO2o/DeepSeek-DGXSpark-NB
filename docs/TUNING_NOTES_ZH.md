# 深度工程调优手记与 A/B 排坑账本（`4× DGX Spark GB10`）

> [English](TUNING_NOTES.md) · **简体中文** · [返回中文主文档](../README_ZH.md)

本文记录在 4× NVIDIA DGX Spark (`sm_121a`) 无交换机双轨 Ring4 集群上调优 `ds41-fast v0.7.8` 的**硬件排障取证、底层 PCIe/RDMA/CUDA 优化发现，以及全部经 A/B 实测证伪的负优化开关**。

---

## 一、2025 批次 DGX Spark 无日志硬断电的治本修复

### 现场取证
早期出厂的 `NVIDIA_DGX_Spark` 节点在 RoCEv2 + GPU 混合突发负载下反复出现无日志硬断电（无 OOM、无 Kernel Panic、无 Xid）。以 0.5 秒粒度抓到的断电前一刻遥测仅 **`75°C / 44.6 W`**，直接排除过热或超功耗，锁死根因为 2025 出厂固件的 **EC（嵌入式控制器）/ USB-C PD 瞬态保护误触发**（原固件 `BIOS 5.36_0ACUM018`、`EC 0x03000508`、`SoC 0x02009b0b`、`PD 0x00000516`）。

### 治本方案
通过 `fwupdmgr` 刷入 NVIDIA 官方全部 3 个 High-Urgency UEFI 固件包后彻底根治：
- **BIOS**：`5.36_0ACUM018` → **`5.36_0ACUM028`**
- **EC**：`0x03000508` → **`0x03000d07`**
- **SoC / UEFI / GPU FW**：`0x02009b0b` → **`0x02009e0f`**
- **USB-C PD**：`0x00000516` → **`0x00000519`**

> **注意（`fwupd 2.0.20`）**：`--no-reboot` 已废弃，使用 `echo "n" | fwupdmgr update -y` 后逐台重启（每台 UEFI 刷写约 7.5 分钟）。

---

## 二、动态锁频甜蜜点：`2200` vs `2300` vs `2400 MHz`

切忌在桌面机箱 GB10 上完全解锁 `-rgc`（`3003 MHz`）跑持续 256K 预填。同口径全套压测对比：

| 频率上限 | 4 节点峰值功耗 | Head 峰值温度 | 持续 64K / 128K 预填 | `C=8` / `C=32` 并发 | 结论 |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `300–2200 MHz` | `53.7–58.1 W` | `84°C` | `15,404 / 15,370` | `366.8 / 528.7` | 极静音保守档 |
| **`300–2300 MHz`（推荐）** | **`59.9–65.3 W`** | **`81–84°C`（零降频）** | **`15,645 / 15,468`** | **`379.0 / 618.1`** | **持续性能与能效绝对甜蜜点** |
| `300–2400 MHz` | `67.8–72.5 W` | **`85°C`（撞温控墙）** | 冷态 `15,960`，热态跌至 `15,174` | 热态 `328.2 / 515.4` | 仅适合冷态短时冲榜，长压热衰 |

---

## 三、ConnectX-7 PCIe `MaxReadReq = 512 B → 4096 B`

通过 `lspci -vv` 排查 4 节点全部 16 个 ConnectX-7 200GbE 功能（Gen5×4 `32GT/s`），发现系统启动默认全部锁在 **`CAP_EXP+08=0x295f`（`MaxReadReq 512 bytes`）**。

通过 `setpci -s $bdf CAP_EXP+08.w=5000:7000` 将其扩至 **`4096 B`**（并持久化至 `systemd/roce-pcie-tune.service`），大块 RoCEv2 RDMA 传输的 PCIe 读事务直接减少 **8 倍**，配合 `SPARKNET_ROCE_IDLE_SPIN_MS=2000`，全程保持 **`0 / 16`** 错包。

---

## 四、旁路升级 `CUDA 13.5.79 + cuBLASLt 13.11`（免换 580 驱动）

在 Ubuntu 预编译 `linux-modules-nvidia-580-open-7.0.0-1019-nvidia-64k` 驱动（`580.178.04`）上旁路安装 `CUDA 13.5.79` 并重编 `libds41_fast.so`（搭配 `DS41_CUDA_LIB_DIR=/usr/local/cuda-13.5/lib64`），**无需动内核驱动或 DKMS**：同频下 Decode 立涨 **`+1.6 tok/s`**，64K 预填 TTFT 追平官方 `Driver 595`（`4.278 s` vs `4.27 s`）。

---

## 五、内存与投机侧车账本（`16 GiB` Engram + `SpecMem` + `Corpus Suffix`）

- **`16 GiB` Engram 热缓存**：拉满单节点上限 `16384 MiB`（全集群 `64 GiB` / `2.225 亿` 行），即使同时承压 **`4× 131K（523.5K 活跃 KV）` + `262K` 捞针**，4 节点最低 `MemAvailable` 仍稳守 **`6,036–6,681 MiB`**（近 2 倍看门狗红线）。
- **Pass 28B Corpus Suffix 摘要避坑**：`src/engine/14_c_api.cuh` 校验的是 `rank0.ds41` 文件头 `56..88` 字节的 **`checkpoint_sha256`**，而非 `tokenizer.json` 的哈希；传错会导致静默 fail-closed（`continuing with empty tree`）。
- **持久化投机记忆 (`DS41_SPEC_MEM=1`)**：`104.8 万` 槽位 `O(1)` 跨请求无损投机记忆（`< 5 µs`、FIPS-180-4 SHA-256 校验），叠加 `PCIe MRRS 4096B` 与 `16G Engram` 将 `C=32` 从 `528.7` 推升至 **`618.13 tok/s`（`+16.9%`）**。

---

## 六、经 A/B 实测证伪的负优化清单（切勿开启）

| 测试开关 / 方案 | 本集群 4× DGX Spark 实测结果 | 决策 |
| :--- | :--- | :---: |
| `DS41_CDFP16_RS=1` + `DS41_W2_DIRECT_MR_CDFP16=1` | 64K 预填暴跌 **`-33%`**（`15.3K → 10.3K`），200G RoCE 下编解码反成瓶颈 | **弃用** |
| `DS41_DSPARK_SVD_HEAD=1`（Rank-256 SVD） | `1214` LM Head 呈高秩特性，召回跌至 `3.1%`，Decode 崩至 `50 tok/s` | **弃用** *(用 `DS41_DSPARK_INT4_HEAD=1`)* |
| `DS41_DSPARK_GUMBEL_1AG=1` | Code 从 `129.4` 跌至 `119.6`（`-7.6%`），Prose 从 `81.7` 跌至 `76.2`（`-6.7%`） | **弃用** |
| `DS41_C1_GPU_PIPELINE=1` | 阻塞 `K5 → K7/K8` 升级，Prose 从 `81.1` 跌至 `78.8 tok/s` | **弃用** |
| `DS41_MHC_SIDE_STREAM=3` | 相比默认 `mode=1` 无正向收益 | **保持默认 `1`** |
| 自训 `B2 Adapter`（25 组 `T=1.0` / 9,453 行） | 严格 5 折 OOF `top1_acc` `72.42% → 72.25%`，`E[acc]@K=5` 为 `-0.0085`（内置校准已高度贴合 `wob-l10-35`） | **数据证伪弃用** |
| `W1W3_M96 / W1W3_P16A / W2_L2PIN / DISCARD_L2` | 上游 GB10 实测均慢于默认路径 | **跳过** |
| `DS41_CERT_HI4_LOW_M=1` | 单路 Cold Prose 暴跌 **`-41%`**（`95.83 → 56.68 tok/s`） | **弃用** |
| `DS41_SAM_CHAIN_MAX_B=4` 或 `8` | `C=8` 触发 CUDA Graph 形状抖动，混合并发从 `261.6` 跌至 `242.9–247.1 tok/s` | **弃用** *(保持默认 `2`)* |
| `22–24 GiB` Engram vs `20 GiB` Engram（`ultra8+`） | `22–24 GiB` 将空闲余量压至 `5.6–5.9 GiB`，且未在单路与 `C=8` 代码场景反超 `20 GiB`（空闲 `8.0–8.6 GiB`） | **锁定 `20 GiB` 黄金甜点** |
