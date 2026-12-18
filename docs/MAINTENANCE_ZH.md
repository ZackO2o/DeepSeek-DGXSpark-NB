# 运维、升级与故障回滚手册（`4× NVIDIA DGX Spark · ds41-fast`）

> 本文档面向后续日常巡检、版本升级、档位切换与紧急回滚，全部命令均经过 4 节点生产集群实测验证。

---

## 一、日常巡检与一键档位切换

在 Head 节点（`rank0`）执行：

```bash
# 1. 查看当前档位、HFD-1214 / Engram 加载状态及 4 节点实时内存/温度/频率
/root/ds41-fast/scripts/switch-profile.sh status

# 2. 切换至 8 人满血极致档（默认生产推荐：16 槽 = 8 活跃 + 8 热停泊 / R=32 HFD / 20G Engram / L14_MULTI=1）
/root/ds41-fast/scripts/switch-profile.sh ultra8

# 3. 切换至 64 并发通用高吞吐档（64 槽 / 12.58M KV / 16G Engram，支持 16–64 路突发并发）
/root/ds41-fast/scripts/switch-profile.sh max64
```

### 正常健康基线标准
| 巡检项 | 正常标准 | 异常排查入口 |
| :--- | :--- | :--- |
| API 健康口 | `curl -fsS http://127.0.0.1:8199/health` → `{"status":"ok"}` | 查看 `/root/.cache/ds41-fast-cluster/rank0.log` |
| `ultra8` 引擎标识 | `HFD-1214 fast-weights ready (slots=16/16, ..., R=32, 32.55 MiB)` | 确认 `libds41_fast.so` 已打 `patches/ultra8-plus.patch` |
| `ultra8` Engram 状态 | `cache=20480MiB ... / 68874886 rows ... l14_c1=1,l14_multi=1` | 确认 `cluster.conf` 含 `DS41_ENGRAM_DRAFT_PREFETCH_L14=1` |
| 4 节点空闲/重压可用内存 | 空闲 `~6.0–8.6 GiB`，重压最低 **`≥ 5.5 GiB`**（看门狗红线 `3,072 MiB`） | 若低于 `4.5 GiB` 检查是否有外部进程占用或调低 Engram |
| 4 节点 GPU 温度 / 锁频 | 满载 `76–84°C`，频率锁定 **`300–2300 MHz`** | `systemctl status gpu-clock-lock.service` |
| 16 路 200GbE RDMA 错包 | 4 节点 × 4 口 `hw_counters` 错包合计 **`0 / 16`** | 检查 `roce-pcie-tune.service`（`MaxReadReq=4096 B`） |

---

## 二、安全升级 `ds41-fast` / `dgx-spark-networking` 流程

> [!IMPORTANT]
> **两条血泪铁律（升级前必读）：**
> 1. **必须先停服再编译**：`nvcc -j8` 峰值吃 `~3.5–5 GiB` 内存，若带载编译会触发 `3,072 MiB` 内存看门狗优雅停服；
> 2. **编译必须带 `SPARKNET_DIR`**：漏传会导致运行期报错 `libds41_fast.so was built without SPARKNET_DIR`。

```bash
# 1. 4 节点备份当前稳定版 libds41_fast.so（以防需要秒级回滚）
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  ssh root@$h 'cp -a /root/ds41-run/libds41_fast.so /root/ds41-run/libds41_fast.so.bak-$(date +%Y%m%d)'
done

# 2. 安全停服（释放 121 GiB 内存用于高速多线程编译）
/root/ds41-fast/scripts/cluster_4x_stop.sh --config /root/ds41-fast/cluster.conf

# 3. 拉取上游新版本并重新应用 ultra8+ 补丁
cd /root/ds41-fast
git fetch --all && git checkout <new_tag_or_commit>
git apply /path/to/DeepSeek-DGXSpark-NB/patches/ultra8-plus.patch

# 4. 使用旁路 CUDA 13.5 + SPARKNET 全量编译（约 7–8 分钟）
make -B -j8 lib-cuda \
  NVCC=/usr/local/cuda-13.5/bin/nvcc \
  CUDA_PATH=/usr/local/cuda-13.5 \
  SPARKNET_DIR=/root/dgx-spark-networking

# 5. 校验编出的 .so 确实包含 sparknet 与 engram_uring 符号
strings build/libds41_fast.so | grep -E "sparknet Direct-MR|engram_uring" | head -n 4

# 6. 原子分发至全部 4 节点并核验 SHA-256 完全一致
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  scp build/libds41_fast.so root@$h:/root/ds41-run/libds41_fast.so.new
  ssh root@$h 'mv -f /root/ds41-run/libds41_fast.so.new /root/ds41-run/libds41_fast.so && sha256sum /root/ds41-run/libds41_fast.so'
done

# 7. 重新拉起服务并执行一键验收
/root/ds41-fast/scripts/switch-profile.sh ultra8
python3 /path/to/DeepSeek-DGXSpark-NB/scripts/benchmark_cert_suite.py --base-url http://127.0.0.1:8199 --mode all
```

---

## 三、秒级紧急回滚方案

### 场景 A：仅需退回 64 并发高吞吐档（无需换二进制）
```bash
/root/ds41-fast/scripts/switch-profile.sh max64
```

### 场景 B：升级新版本异常，秒级回退到原版 `v0.7.8` 二进制
```bash
/root/ds41-fast/scripts/cluster_4x_stop.sh --config /root/ds41-fast/cluster.conf
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  ssh root@$h 'cp -af /root/ds41-run/libds41_fast.so.v078.orig /root/ds41-run/libds41_fast.so && sha256sum /root/ds41-run/libds41_fast.so'
done
/root/ds41-fast/scripts/switch-profile.sh max64
```

---

## 四、硬件底层巡检命令速查

```bash
# 检查 4 节点固件（2025 批次 NVIDIA DGX Spark 必须为 BIOS 5.36_0ACUM028）
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  ssh -n root@$h 'echo "$(hostname): BIOS=$(cat /sys/class/dmi/id/bios_version)"'
done

# 检查全部 16 口 ConnectX-7 PCIe MaxReadReq 是否为 4096 bytes
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  ssh -n root@$h 'echo "=== $(hostname) ==="; lspci -d 15b3: -vv 2>/dev/null | grep -E "^[0-9a-f]|MaxReadReq"'
done

# 检查 4 节点全部 16 路 RoCEv2 硬件错误计数（全为 0 即完美）
for h in 198.51.100.11 198.51.100.12 198.51.100.13 198.51.100.14; do
  ssh -n root@$h 'printf "%-12s " "$(hostname)"; for d in /sys/class/infiniband/roce*/ports/1/hw_counters; do [ -d "$d" ] || continue; e=$(grep -h "" "$d"/rx_icrc_encapsulated "$d"/packet_seq_err "$d"/rnr_nak_retry_err "$d"/out_of_sequence 2>/dev/null | awk "{s+=\$1} END{print s+0}"); printf "%s=%s " "$(echo $d | cut -d/ -f5)" "$e"; done; echo ""'
done
```

---

## 五、已验证禁区（切勿在后续调优中重复踩坑）

1. **不要把 `--max-slots` 死设为 `8`**：会导致 8 人全满时 `PREFIX_PARK` 停泊槽归零、多轮 100×~200× 前缀复用彻底失效；始终保持 **`16` 槽（8 活跃 + 8 停泊）**。
2. **不要盲开已证伪负优化开关**：`DS41_CERT_HI4_LOW_M=1`（`-41%` 单路 Cold）、`DS41_SAM_CHAIN_MAX_B=4/8`（`C=8` 图抖动）、`DS41_CDFP16_RS=1`（`-33%` 预填）、`DS41_DSPARK_SVD_HEAD=1`（召回崩塌）、`DS41_DSPARK_GUMBEL_1AG=1`（`-7.6%` 解码）、`DS41_C1_GPU_PIPELINE=1`。
3. **不要在桌面机箱解锁 `-rgc`（`3003 MHz`）跑长压**：始终保持持久化 **`300–2300 MHz`**（`gpu-clock-lock.service`）。
4. **不要让单节点 `MemAvailable` 长期低于 `5 GiB`**：`20 GiB/节点` Engram 是兼顾 80 GiB 高命中率与 `6.0–6.6 GiB` 极限抗压余量的最佳平衡点。
