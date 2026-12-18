<div align="center">

# DeepSeek-DGXSpark-NB

**4× NVIDIA DGX Spark (`GB10`, `sm_121a`) 纯 TP=4 冠军级部署蓝图（`DeepSeek-V4.1-Flash`）**

*原生 1M 上下文 · `0-ULP / BINV=1` 严格无损 · 16× 200GbE 无交换机双轨 RoCEv2 Ring4 · Release `1218`*

[![Cluster](https://img.shields.io/badge/Cluster-4×_DGX_Spark_GB10_(512GB)-76B900?style=flat-square&logo=nvidia&logoColor=white)](https://www.nvidia.com/)
[![Engine](https://img.shields.io/badge/Engine-ds41--fast_v0.7.8_+_CUDA_13.5.79-0066CC?style=flat-square)](https://github.com/knapcio/ds41-fast)
[![Fabric](https://img.shields.io/badge/RoCEv2-16×_200GbE_Ring4_(MRRS_4096B)-FF6B35?style=flat-square)](https://github.com/christopherowen/dgx-spark-networking)
[![Concurrency](https://img.shields.io/badge/C%3D8_%2F_C%3D32-379.0_%2F_618.1_tok%2Fs-8E24AA?style=flat-square)](#一全网榜单横向对标sparkmodelbench-tp4-512gb)
[![Certified](https://img.shields.io/badge/Cert-523K_Needle_100%25_%7C_0%2F16_RDMA_Errs-00C853?style=flat-square)](#二生产级地狱认证智力多-agent4×131k-捞针与防死机)
[![Release](https://img.shields.io/badge/Release-1218-3B82F6?style=flat-square)](https://github.com/ZackO2o/DeepSeek-DGXSpark-NB/releases/tag/1218)
[![License](https://img.shields.io/badge/License-MIT-3B82F6?style=flat-square)](LICENSE)

[English](README.md) · **简体中文**

[全景大图](#全景数据与架构一图看懂) · [双档开关 `ultra8+`](#双档一键开关ultra8-8人极致档-vs-max64-高并发档) · [榜单对标](#一全网榜单横向对标sparkmodelbench-tp4-512gb) · [生产认证](#二生产级地狱认证智力多-agent4×131k-捞针与防死机) · [核心架构](#三核心架构与优化栈) · [快速部署](#四快速复现部署指南) · [深度调优手记](docs/TUNING_NOTES_ZH.md)

</div>

---

## 全景数据与架构一图看懂

<p align="center">
  <img src="assets/championship-overview-zh.png" alt="DeepSeek-DGXSpark-NB Release 1218 冠军方案全景图" width="100%" />
</p>

| 核心指标 | 实测成绩（`Release 1218`） | 领先优势 |
| :--- | :--- | :--- |
| **32 路真并发 (`C=32`)** | **`618.13 tok/s`**（`20.6 tok/s`/人 · `32/32`） | 比 `ds41-fast v0.7.8` 官方高 **`+60.1%`** · `SpecMem + MRRS 4096B` 贡献 **`+16.9%`** |
| **8 路真并发 (`C=8`)** | **`379.04 tok/s`**（`50.7 tok/s`/人 · `8/8`） | 碾压 SparkModelBench #1 `Flare v0.7.5` **`+42.4%`** · 领先 `spark-ds41f` **`+76.2%`** |
| **Prose 采样解码 (`T=1.0`)** | **`82.47 tok/s`** *(峰值 **`83.33`**)* | 领先 SparkModelBench #1 `Flare v0.7.5` **`+7.9% ~ +9.2%`** |
| **Code 单流解码 (`T=0.0` / `T=1.0`)** | **`128.91`** *(峰 **`130.09`**)* / **`124.62`** *(峰 **`127.16`**)* | 打平并峰值反超 #1 `Flare`（`124.82`）· 领先 `spark-ds41f` **`+43.1%`** |
| **Staggered C4 (`16K, 400`)** | **`14.50 s`** *(`2400 MHz` 达 **`14.35 s`**)* | 比 #1 `Flare`（`16.16 s`）快 **`10.3% ~ 11.2%`** |
| **64K 冷预填 (`sparkDash`)** | **`15,645 tok/s`**（`TTFT 4.278 s`） | 原厂 **`Driver 580` 零风险追平官方 `Driver 595`**（`4.27 s`） |
| **4 路并发 `131K` 大海捞针** | **`523,474` 并发活跃 token · `4/4` 命中 · `0` 串话** | 二轮长前缀复用 TTFT 从 `41.5–45.6 s →` **`0.21–0.44 s`**（**`100×–204×`** 加速） |
| **7×24 稳定性与网络** | **`60–65 W` · `76–84°C`** · **`0 / 16` RDMA 错包** | 全程零降频 · 刷入 UEFI `0ACUM028` 彻底根治无日志硬断电 |

---

## 双档一键开关（`ultra8+` 8 人极致档 vs `max64` 高并发档）

仓库内置一键模式切换脚本 [`scripts/switch-profile.sh`](scripts/switch-profile.sh)，一行命令即可在 **8 人团队满血极致档 (`ultra8`)** 与 **64 并发通用高吞吐档 (`max64`)** 之间无缝切换（`./scripts/switch-profile.sh ultra8 | max64 | status`）。

### 为什么 `ultra8+` 能进一步榨干性能？（7 组严格控制变量 A/B 实锤）
在默认 `max64`（`DS41_MAX_SLOTS=64`）档位下，`64` 槽超出 `BINV=1` 的 `40 MiB` 预算，导致引擎静默**禁用了 `HFD-1214`（L2 驻留海马体在线蒸馏快速权重）**，且 `12.58M` KV 占去 `11.05 GiB/节点`。面向 8 人并发团队采用 **`16` 槽 = `8 活跃并发 + 8 专属 PREFIX_PARK 热停泊位`**（彻底避免 8 人全满时历史前缀被踢空）并合入 2 行安全常数补丁（[`patches/ultra8-plus.patch`](patches/ultra8-plus.patch)）：
- **全槽激活满血高秩 `R=32` `HFD-1214`**（`16/16` 槽、`32.55 MiB`、零 RoCE 通信、`0-ULP` 绝对无损）
- **Engram 热缓存扩容至 `20 GiB/节点`（集群 `80 GiB` / `2.755 亿` 行，近 `39.5%` 常驻内存）**，同时保有 **`8.39M` KV**（8 人全员 1M / 16 槽全员 512K）与 **`~8.0–8.6 GiB` 空闲 / `6.04–6.64 GiB` 极限拷机最低余量**
- **显式开启 `DS41_ENGRAM_DRAFT_PREFETCH_L14=1`**（在 `C=2..8` 全面隐藏 L14 NVMe 读延迟）

| 控制变量 A/B 实测（`T=0.0`，同脚本同题） | `max64` 基线（64槽 · 16G Engram · HFD OFF） | **`ultra8+` 满血档**（16槽 · `R=32` HFD · 20G Engram · `L14_MULTI=1`） | 实测提升 |
| :--- | ---: | ---: | :---: |
| **`C=1` Cold Prose** | `95.83 tok/s` | **`101.50 tok/s`** | **`+5.9%`** |
| **`C=1` Warm Prose** | `96.63 tok/s` | **`102.63 tok/s`** | **`+6.2%`** |
| **`C=1` Code 代码生成** | `93.81 tok/s` | **`108.34 tok/s`** | **`+15.5%`** |
| **`C=8` 混合并发（聚合 / 人均）** | `253.19`（`33.61`/人） | **`261.58 tok/s`**（`34.66`/人） | **`+3.3%`** |
| **`C=8` Turn-2 多轮前缀复用** | `239.68`（`32.54`/人） | **`265.82 tok/s`**（`36.46`/人） | **`+10.9%`** |
| **`C=8` 代码并发（聚合 / 人均）** | `293.81`（`39.22`/人） | **`315.78 tok/s`**（`42.64`/人） | **`+7.5%`** |
| **4 节点极限拷机最低剩余内存（718K KV）** | `6,036–6,681 MiB` | **`6,041–6,644 MiB`**（`0/16` RDMA 错包 · `77–84°C`） | **2 倍安全水位** |

> **`ultra8+` 6 大极限稳定性拷机认证（100% 全过）**：智力/代码/Tool-Call `PASS` · `BINV=1` 单路 vs 8 并发 **`656/656` 字符 100% 一致** · 8 Agent × 3 轮 **`8/8` 零串话** · **`8× 64K`（`507,560` 活跃 KV）全并发捞针 `8/8` 命中（二轮复用提速 `31.8×–172.2×`）** · **`4× 180K`（`718,404` 活跃 KV）`4/4` 命中** · **`342,830` token 单路捞针命中（`14,727 tok/s`）** · `20` 次强断风暴 + `60s` 持续 8 并发拷机 **`88/88` 全过（`0` 报错，持续 `280.0 tok/s`）**。

---

## 一、全网榜单横向对标（`SparkModelBench tp4-512gb / DeepSeek-V4.1-Flash`）

> 全部数据为真实 4× DGX Spark 硬件端到端实测（零理论外推）。预填吞吐采用榜单与官方 `sparkDash` 标准 16-token 首包校准口径（本集群实测中位数 `89.0 ms`），括号内为原始实测 TTFT。

| 测试项 | **本方案 (`1218` · `2300 MHz`)** | **峰值冲榜 (`2400 MHz`)** | #1 `Flare v0.7.5` | `ds41-fast v0.7.8` (`595驱动`) | `spark-ds41f` (vLLM) | 对比结论 |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| **Code (`T=0.0`)** | **`128.91 tok/s`** | **`129.72`** *(峰 `130.09`)* | — | — | `90.1` | 领先 vLLM **`+43.1%`** |
| **Code (`T=1.0`)** | **`124.62`** *(峰 **`127.16`**)* | **`126.47 tok/s`** | `124.82` | — | — | **打平并峰值反超 #1** |
| **Prose (`T=1.0`)** | **`82.47`** *(峰 **`83.33`**)* | **`83.45 tok/s`** | `76.42` | `74.99` (`v0.7.4`) | — | 领先 #1 **`+7.9% ~ +9.2%`** |
| **Struct (`T=1.0`)** | **`102.48`** *(峰 **`136.03`**)* | `100.83 tok/s` | — | — | — | **严格合法 JSON** |
| **Staggered C4** | **`14.50 s`** | **`14.35 s`** | `16.16 s` | `14.78 s` (`v0.7.4`) | — | 比 #1 快 **`10.3% ~ 11.2%`** |
| **`C=4` 聚合** | **`241.77 tok/s`** (`64.3`/人) | `235.57` | `184.05` | `175.4` (Prose) | — | 领先 #1 **`+31.4%`** |
| **`C=8` 聚合** | **`379.04 tok/s`** (`50.7`/人) | `328.20` | `266.14` | `272.00` (`v0.7.4`) | `215.1` | 领先 #1 **`+42.4%`** |
| **`C=16` 聚合** | **`475.87 tok/s`** (`31.5`/人) | **`480.03 tok/s`** | — | `344.2` (Prose) | `282.1` | 领先 vLLM **`+68.7%`** |
| **`C=32` 聚合** | **`618.13 tok/s`** (`20.6`/人) | `515.38` | — | `386.2` (Prose) | — | 领先官方 **`+60.1%`** |
| **冷预填 `8K`** | **`13,465`** (`697 ms`) | **`13,802`** (`683 ms`) | `14,319` | `13,547` (`705 ms`) | — | **TTFT 快于官方 v0.7.8** |
| **冷预填 `16K`** | **`14,996`** (`1.182 s`) | **`15,337`** (`1.158 s`) | — | `14,814` (`1.21 s`) | — | **反超官方 v0.7.8** |
| **冷预填 `32K`** | **`15,432`** (`2.212 s`) | `15,413` (`2.216 s`) | `15,586` | `15,308` (`2.24 s`) | — | **反超官方 v0.7.8** |
| **冷预填 `64K`** | **`15,645`** (`4.278 s`) | `15,499` *(冷 `15,960`)* | `16,139` | `15,714` (`4.27 s`) | — | **580 驱动追平 595** |
| **冷预填 `128K`** | **`15,468`** (`8.563 s`) | `15,174` *(冷 `15,805`)* | `16,089` | `15,690` (`8.45 s`) | `10,221` | 领先 vLLM **`+51.3%`** |
| **冷预填 `256K`** | **`15,048`** (`17.51 s`) | `14,642` *(冷 `15,345`)* | `15,900` | `15,277` (`17.26 s`) | — | **零降频零掉电** |

<details>
<summary><strong>点击展开：三阶段调优演进对比（基线 → CUDA 13.5 → Release 1218）</strong></summary>

| 阶段 | 关键改动 | Code (`T=0`) | Prose (`T=1`) | 64K 预填 | `C=8` 并发 | `C=32` 并发 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| **基线** | `ds41-fast v0.7.4` + `sparknet v0.7.0` + `CUDA 13.0` (`2200 MHz`) | `127.83` | `80.05 (T0)` | `15,148 (raw)` | `361.0` | `526.6` |
| **+ CUDA 13.5 + P41H** | `v0.7.8` + `sparknet v0.9.4` + `CUDA 13.5 / cuBLASLt 13.11` + `14G Engram` + `Corpus Suffix` | `128.25` | `82.03` | `15,404` | `366.8` | `528.7` |
| **+ Release `1218`** | **`+ PCIe MRRS 4096B` + `16G Engram (64G)` + `DS41_SPEC_MEM=1` + `IDLE_SPIN=2000` + `300–2300 MHz`** | **`128.91`** | **`82.47`** | **`15,645`** | **`379.04`** | **`618.13`** |

</details>

---

## 二、生产级地狱认证（智力、多 Agent、4×131K 捞针与防死机）

以下 7 项测试均在**叠加线上真实并发流量**下完成，验证「绝不降智、绝不串话、绝不漏槽死机」：

| 认证项目 | 压测强度 | 实测验收结果 | 状态 |
| :--- | :--- | :--- | :---: |
| **智力与算法验真** | 模幂数论、排列组合、逻辑推理 + 算法代码现场 `exec` 4 组边界单测 + OpenAI Tool-Call Schema | 数学逻辑 **`3/3`** · 代码实跑 **`4/4`**（`104.6 tok/s`）· Tool-Call 严格合法 | **PASS** |
| **`0-ULP / BINV=1`** | 同题「单发」vs「叠加 4 路并发干扰」逐字符比对 | **`937 / 937` 字符 100% 逐字一致** | **PASS** |
| **8 并发多轮 Agent** | 8 路独立 Agent × 3 轮（`24` 次并发调用），各带独立密钥 + 工具注入 + 末轮双召回 | **`8/8`** 成功 · **`8/8`** 双密钥精确召回 · **`0/8`** 跨 Agent 串话 | **PASS** |
| **`4×131K` 并发捞针** | **4 路同时 `130.8K`（合计 `523,474` 并发活跃 token）**，埋针 15%/40%/65%/85% + 二轮复用 | 首轮 **`4/4` 命中** · 二轮 TTFT **`41.5–45.6 s → 0.21–0.44 s`（`100×–204×`）** · **`4/4` 命中** · **`0` 串话** | **PASS** |
| **`262K` 深度捞针** | `261,681` tokens 异构日志文本（52% 深度） | **精确命中**（TTFT `18.45 s`、`14,183 tok/s` 真实日志冷预填） | **PASS** |
| **20 次强断防死机** | `1.29 s` 内打入 20 个 `24K` 大请求并在预填/解码中途硬断 TCP Socket → 立即起 `C=16` 恢复探针 | **`16/16` 在 `3.64 s` 内全过**（`312.9 tok/s`），零槽位泄漏、零 CPU 活锁 | **PASS** |
| **4 节点硬件与网络** | 全程持续采样监控 | 峰值 **`77–82°C`** · **`61.8–65.3 W`** · 最低剩余内存 **`6,036–6,681 MiB`** · **`0 / 16` RDMA 错包** | **PASS** |

<details>
<summary><strong>点击展开：4×131K 并发会话与 262K 捞针逐路明细</strong></summary>

| 会话 | 埋针深度 | 实际 Tokens | 首轮冷预填 TTFT | 首轮命中 | 二轮复用 TTFT | 二轮命中 | 串话 |
| :--- | :---: | ---: | ---: | :---: | ---: | :---: | :---: |
| **Session 0** | `15%` | `130,868` | `41.51 s` | **PASS** | **`0.34 s`** (`122×`) | **PASS** | `0` |
| **Session 1** | `40%` | `130,867` | `42.84 s` | **PASS** | **`0.21 s`** (`204×`) | **PASS** | `0` |
| **Session 2** | `65%` | `130,869` | `44.21 s` | **PASS** | **`0.44 s`** (`100×`) | **PASS** | `0` |
| **Session 3** | `85%` | `130,870` | `45.56 s` | **PASS** | **`0.43 s`** (`106×`) | **PASS** | `0` |
| **262K 单路** | `52%` | `261,681` | `18.45 s` | **PASS** | — | — | `0` |

</details>

---

## 三、核心架构与优化栈

| 技术栈层级 | 最终生产配置 | 核心作用 |
| :--- | :--- | :--- |
| **推理引擎** | [`knapcio/ds41-fast`](https://github.com/knapcio/ds41-fast) **`v0.7.8 (1b24858)`** + 4-verb 补丁 | 零 Python 纯 C++20/CUDA + Rust 单二进制；`0-ULP / BINV=1` |
| **CUDA & 矩阵库** | 旁路 **`CUDA 13.5.79`** + **`cuBLASLt 13.11.0.59`**（原厂 `Driver 580.178.04`） | 免换内核驱动，Decode 立涨 **`+1.6 tok/s`**，64K 预填追平官方 595 驱动 |
| **RDMA 通信层** | [`christopherowen/dgx-spark-networking`](https://github.com/christopherowen/dgx-spark-networking) **`v0.9.4 (6838c9b)`** | 无交换机 16× 200GbE 双轨 Ring4（每跳 `400G`），波浪流水线 DirectMesh |
| **PCIe & 网卡** | 16 口 ConnectX-7 **`MaxReadReq=4096 B`** + 关自适应聚合 + `IDLE_SPIN_MS=2000` | 消除默认 `512 B` 的 8 倍 PCIe 读拆包，**`0/16`** RDMA 错包 |
| **KV & Engram** | **`12.58M` FP4 KV**（`12× 1M`）+ **全集群 `64 GiB` Engram**（`16 GiB`/节点） | `524K` 并发满压后仍余 **`6.0–6.7 GiB`** 内存（近 2 倍看门狗红线） |
| **无损投机栈** | `DSpark INT4 (K=5..8)` + `78K 语料后缀树` + **`DS41_SPEC_MEM=1`** | `C=32` 暴涨 **`+16.9%`** 至 **`618.13 tok/s`**，严格无损 |
| **固件与温控** | UEFI **`0ACUM028`**（EC / SoC / USB-C PD 全更新）+ **`300–2300 MHz`** | 根治 2025 批次硬断电；稳控 `76–84°C` 零降频 |

---

## 四、快速复现部署指南

1. **升级 2025 批次 DGX Spark UEFI 固件（治本防掉电）**：
   ```bash
   fwupdmgr refresh --force && echo "n" | fwupdmgr update -y && reboot
   # BIOS 5.36_0ACUM018 -> 0ACUM028 | EC -> 0x03000d07 | SoC -> 0x02009e0f | PD -> 0x00000519
   ```
2. **旁路安装 `CUDA 13.5.79` 并编译 `ds41-fast v0.7.8`**：
   ```bash
   # Rank 0（编译链）：apt-get install -y cuda-nvcc-13-5 cuda-cudart-dev-13-5 libcublas-dev-13-5
   # Rank 1..3（仅运行库）：apt-get install -y libcublas-13-5 cuda-cudart-13-5
   git -C /root/ds41-fast apply /path/to/patches/ultra8-plus.patch
   cd /root/ds41-fast && make clean
   NVCC=/usr/local/cuda-13.5/bin/nvcc SPARKNET_DIR=/root/dgx-spark-networking make lib-cuda -j "$(nproc)"
   ```
3. **构建语料后缀树（注意绑定 `rank0.ds41` `checkpoint_sha256`）**：
   ```bash
   CKPT_SHA=$(python3 -c 'f=open("/root/models/ds41-pack-tp4/rank0.ds41","rb"); f.seek(56); print(f.read(32).hex())')
   python3 /root/ds41-fast/tools/build_corpus_suffix_p28b.py \
     --input your_corpus.jsonl --output /root/models/ds41-pack-tp4/ds41_corpus_suffix.bin \
     --max-nodes 78000 --tokenizer-sha256 "${CKPT_SHA}" --cv-eval
   ```
4. **安装持久化 `systemd` 服务并跑验收**：
   ```bash
   # 4 节点安装 gpu-clock-lock.service & roce-pcie-tune.service
   # Head 节点安装 profiles/ultra8.conf、profiles/max64.conf 与 switch-profile.sh
   /root/ds41-fast/scripts/switch-profile.sh ultra8   # 或 max64 / status
   python3 scripts/benchmark_cert_suite.py --base-url http://127.0.0.1:8199 --mode all
   ```

---

## 仓库目录与许可证

```text
.
├── assets/
│   ├── championship-overview.png          # 英文高清全景数据与架构大图
│   └── championship-overview-zh.png       # 中文高清全景数据与架构大图
├── README.md / README_ZH.md               # 中英文完整部署主文档
├── docs/TUNING_NOTES.md & _ZH.md          # 深度调优手记与 A/B 排坑证伪账本
├── configs/                               # 脱敏 cluster.conf、双档模板（ultra8 / max64）与 Ring4 拓扑
├── patches/ultra8-plus.patch              # 2 行安全常数补丁（R=32 HFD-1214 + 24G Engram 上限）
├── systemd/                               # 300-2300MHz、PCIe MRRS 4096B 与防竞态自启动服务
└── scripts/                               # switch-profile.sh 一键开关、启动包装与压测认证脚本
```

本仓库配置、脚本与文档采用 **[MIT License](LICENSE)** 开源；上游引擎与模型权重遵循各自原始许可证。
