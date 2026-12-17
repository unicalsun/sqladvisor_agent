# PostgreSQL 初始化参数清单

> 适用范围:**自建 PostgreSQL 16**(阿里云 ECS + Alma Linux 8/9)的初始化交付标准
> 配套文档:《PG标准白皮书.md》
> 文档版本:V1.0
> 维护方:Infra / DBA 团队

本清单分两个维度:
- **第一部分:主机初始化**(Alma Linux 操作系统层面)
- **第二部分:数据库参数初始化**(postgresql.conf / pg_hba.conf,按规格分级)

> 使用阿里云 RDS PostgreSQL 的实例不适用本清单主机部分,RDS 参数以控制台"参数管理"统一管理,取值可参考第二部分。

---

## 第一部分:主机初始化(Alma Linux)

### 1.1 基线环境

| 项目 | 标准 |
| --- | --- |
| OS 版本 | Alma Linux 8.9+ / 9.x(内核 4.18+ / 5.14+) |
| 部署形态 | 专机专用,禁止与应用混部 |
| 磁盘 | ESSD PL1 起步,核心库 ESSD PL2/PL3;数据盘独立挂载 `/data`,WAL 与数据同盘可接受(ESSD),高写入核心库建议 WAL 独立盘 |
| 文件系统 | **XFS**(推荐)或 ext4;挂载选项 `noatime,nodiratime` |
| SWAP | 保留但降低使用倾向;PG 对 swap 换页敏感,宁可 OOM 预警扩容也不要默默 swap |

### 1.2 内核参数(`/etc/sysctl.d/99-postgresql.conf`)

```ini
# ---- 共享内存(PG 核心)----
# shmmax/shmall:需 >= shared_buffers;以下按 64G 内存示例,交付时按实际规格计算
# shmmax = 物理内存(字节);shmall = 物理内存 / PAGE_SIZE(4096)
kernel.shmmax = 68719476736                # 64G,按需调整
kernel.shmall = 16777216                   # 64G / 4096,按需调整
kernel.shmmni = 4096

# ---- 内存与 Swap ----
vm.swappiness = 1                          # 尽量避免 swap,换页造成 PG 性能抖动
vm.dirty_ratio = 10                        # 脏页比例上限,配合 PG checkpoint 平滑刷脏
vm.dirty_background_ratio = 3              # PG 场景建议较低值,避免内核集中回写突刺
vm.overcommit_memory = 2                   # PG 官方建议:禁用启发式 overcommit,防 OOM killer 杀 postmaster
vm.overcommit_ratio = 80                   # 与 overcommit_memory=2 配套:可用内存上限 = swap + 80% * RAM
vm.nr_hugepages = <按1.3节计算>            # 启用大页时设置(推荐 16G 以上实例启用)

# ---- 文件句柄 ----
fs.file-max = 2097152
fs.nr_open = 2097152

# ---- 网络核心参数 ----
net.core.somaxconn = 65535
net.core.netdev_max_backlog = 65535
net.core.rmem_max = 16777216
net.core.wmem_max = 16777216
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 87380 16777216

# ---- TCP 连接与端口 ----
net.ipv4.ip_local_port_range = 1024 65535
net.ipv4.tcp_max_syn_backlog = 65535
net.ipv4.tcp_tw_reuse = 1
net.ipv4.tcp_fin_timeout = 30
net.ipv4.tcp_keepalive_time = 600          # PG 默认 tcp_keepalives 依赖系统,建议 600s
net.ipv4.tcp_keepalive_intvl = 30
net.ipv4.tcp_keepalive_probes = 3
net.ipv4.tcp_slow_start_after_idle = 0
net.ipv4.tcp_mtu_probing = 1
net.ipv4.ip_forward = 0                    # 数据库服务器禁止转发
net.ipv4.icmp_echo_ignore_broadcasts = 1
```

生效方式:`sysctl --system`,纳入 Ansible 基线管理。

> **注意**:`vm.overcommit_memory = 2` 要求系统 commit 上限可控;若同机部署了其他内存大户进程,需重新评估该值。

### 1.3 大页与透明大页(THP)

```bash
# 透明大页必须关闭(THP 整理会造成 PG 延迟毛刺)
echo never > /sys/kernel/mm/transparent_hugepage/enabled
echo never > /sys/kernel/mm/transparent_hugepage/defrag
# 写入 /etc/rc.local 或通过 systemd unit / tuned 固化
```

静态大页(HugePages),**16G 以上内存实例推荐启用**:

- 计算方式:`vm.nr_hugepages = shared_buffers / 2MB × 1.05`(预留 5% 余量)
- 例:shared_buffers = 16G → `8192 × 1.05 ≈ 8602`
- 精确方法:数据库启动后读取 `cat /proc/<postmaster_pid>/status | grep Huge`(PG 启动时会打印所需 huge pages,见 postmaster 启动日志)
- 启用后 postgresql.conf 设置 `huge_pages = try`(PG 推荐 try,申请不到自动回退普通页,避免起不来)

### 1.4 资源限制(`/etc/security/limits.d/99-postgresql.conf`)

```ini
postgres  soft  nofile  1048576
postgres  hard  nofile  1048576
postgres  soft  nproc   65535
postgres  hard  nproc   65535
postgres  soft  memlock unlimited    # 启用静态大页时需要
postgres  hard  memlock unlimited
postgres  soft  core    unlimited    # 保留 core dump 能力(排查 crash)
postgres  hard  core    unlimited
```

systemd 服务覆盖(`/etc/systemd/system/postgresql-16.service.d/limits.conf`):

```ini
[Service]
LimitNOFILE=1048576
LimitNPROC=65535
```

### 1.5 磁盘与 IO

| 项目 | 标准 |
| --- | --- |
| IO 调度器 | ESSD(NVMe 虚拟化)设为 `none`;virtio-blk 设为 `noop` |
| 挂载 | `/data` 独立挂载,`noatime,nodiratime`;XFS 建议 `allocsize=16m` |
| 目录规划 | `/data/pg/data`(PGDATA)、`/data/pg/wal`(可选独立盘/符号链接)、`/data/pg/log`(日志)、`/backup`(备份,独立挂载点) |
| 预检 | 交付前 `fio` 压测 4K/8K 随机读写与顺序写(WAL 顺序写敏感),记录基线存档 |

```bash
echo none > /sys/block/nvme0n1/queue/scheduler   # 示例,固化到 udev 规则
```

### 1.6 系统服务与安全

| 项目 | 标准 |
| --- | --- |
| 时间同步 | chronyd 强制开启,使用阿里云 NTP(`ntp.cloud.aliyuncs.com`);**Patroni/etcd 集群对时钟极其敏感**,漂移 > 500ms 必须告警 |
| tuned | `tuned-adm profile throughput-performance`,叠加禁用 THP 的自定义 profile |
| 防火墙 | firewalld 放行 5432(仅内网白名单网段);Patroni(8008)、etcd(2379/2380)按集群内网段放行 |
| SELinux | 保持 Enforcing,PG 数据目录打标签;确需 Permissive 需安全团队审批并登记 |
| 关闭服务 | 关闭不必要服务;禁止安装图形界面 |
| SSH | 仅堡垒机跳转,禁止密码登录,禁止 root 直登 |
| 监控 agent | 云监控 agent + node_exporter(9100)+ postgres_exporter(9187),纳入统一监控 |

### 1.7 主机初始化验收 Checklist

- [ ] sysctl 参数全部生效且固化(`/etc/sysctl.d/99-postgresql.conf`)
- [ ] THP 关闭且重启后仍关闭;huge_pages 按规划申请成功
- [ ] limits 生效(`su - postgres -c 'ulimit -n'` = 1048576)
- [ ] chronyd 同步正常(`chronyc tracking` offset < 10ms)
- [ ] 磁盘挂载/调度器符合规划,fio 基线已存档
- [ ] 防火墙、SELinux、堡垒机访问验证通过
- [ ] 监控 agent 上线,告警联调完成

---

## 第二部分:数据库参数初始化(postgresql.conf)

### 2.1 规格分级说明

参数按内存规格给出三档基线,**shared_buffers 一般取物理内存的 25%**(PG 依赖 OS page cache,不同于 MySQL 的 50%-70%):

| 档位 | 规格 | shared_buffers | 典型用途 |
| --- | --- | --- | --- |
| S(一般业务) | 4C8G | 2GB | P2 一般业务 |
| M(重要业务) | 8C16G | 4GB | P1 重要业务 |
| L(核心交易) | 16C64G | 16GB | P0 核心交易 |

### 2.2 连接与内存

```ini
# ---- 连接 ----
listen_addresses = '0.0.0.0'                # 内网监听;配合 pg_hba 白名单控制
port = 5432
max_connections = 500                       # S档200/M档500/L档1000;PG 连接=进程,严禁无限上调
                                            # 超过需求必须走 PgBouncer/RDS 代理,而非加 max_connections
superuser_reserved_connections = 10

# ---- 共享内存 ----
shared_buffers = 2GB                        # 内存的25%;S档2GB / M档4GB / L档16GB
huge_pages = try                            # 配合主机静态大页
dynamic_shared_memory_type = posix

# ---- 工作内存(按连接计,不是全局!)----
# work_mem 上限估算:物理内存 × 25% / (max_connections × 平均每个查询2倍消耗)
work_mem = 8MB                              # S档8MB / M档16MB / L档32MB;复杂分析会话可会话级调高
maintenance_work_mem = 512MB                # vacuum/create index 用;L档可设1-2GB
autovacuum_work_mem = -1                    # 跟随 maintenance_work_mem

# ---- 其他缓存 ----
effective_cache_size = 6GB                  # 内存的50%-75%,优化器评估缓存命中;S档6G/M档12G/L档48G
temp_buffers = 16MB
max_prepared_transactions = 0               # 默认0;除非明确使用两阶段提交,禁止开启
```

### 2.3 WAL 与复制(高可用红线)

```ini
# ---- WAL ----
wal_level = replica                         # 需要逻辑订阅/CDC 时改 logical
max_wal_size = 4GB                          # 检查点间 WAL 上限,写高峰避免频繁 checkpoint;L档8-16GB
min_wal_size = 1GB
wal_buffers = 64MB                          # 8.0+ 建议显式设置;默认 -1 亦可(约 shared_buffers/32)
wal_compression = on                        # 压缩 full page write,降低 WAL 量
wal_log_hints = on                          # 若计划使用 pg_rewind(自建 Patroni 必备)必须开启
wal_keep_size = 4GB                         # 主库为从库保留的 WAL 余量(兜底,主要靠复制槽)

# ---- 检查点(平滑写入,避免高峰 IO 突刺)----
checkpoint_timeout = 15min                  # 默认5min太短,交易库拉长到15min
checkpoint_completion_target = 0.9          # 检查点写入分摊到90%周期
max_wal_senders = 10                        # 从库+备份(pgBackRest)共用,预留足够

# ---- 复制 ----
hot_standby = on
hot_standby_feedback = on                   # 从库反馈 xmin,避免主库 vacuum 清理从库在用的行
                                            # 注意:从库长查询会反过来阻塞主库回收,需配合监控
max_replication_slots = 10
synchronous_commit = remote_apply           # P0 核心库(强一致);P1 可 on;P2 可 off 换性能
# synchronous_standby_names = 'FIRST 1 (pg_standby1)'   # 自建同步复制时配置(P0)

# ---- 恢复目标(从库)----
# recovery_min_apply_delay = 0              # 如需延迟从库(防误删兜底)可设置,如 1h
```

### 2.4 autovacuum(PG 生命线,禁止关闭)

```ini
autovacuum = on                             # 禁止关闭!
track_counts = on                           # autovacuum 依赖
autovacuum_max_workers = 4                  # 默认3,大库/多表调到4-6
autovacuum_naptime = 30s                    # 默认1min,高频更新库缩短
autovacuum_vacuum_threshold = 50
autovacuum_vacuum_scale_factor = 0.05       # 默认0.2对亿级大表太迟钝,全库降到0.05-0.1
autovacuum_analyze_scale_factor = 0.02      # 统计信息及时更新,防执行计划漂移
autovacuum_vacuum_cost_limit = 2000         # 默认200太保守,ESSD 环境放宽到2000
autovacuum_vacuum_cost_delay = 2ms          # 降低限速延迟,让 vacuum 跑得动
vacuum_cost_page_dirty = 10                 # 适度降低写成本,配合上面两参数
# 大表(亿级)必须单独设置表级参数,示例:
# ALTER TABLE order_detail SET (autovacuum_vacuum_scale_factor = 0.01, autovacuum_vacuum_threshold = 10000);
```

### 2.5 查询规划与执行

```ini
random_page_cost = 1.1                      # ESSD 场景:随机/顺序 IO 代价接近(默认4为机械盘)
effective_io_concurrency = 200              # SSD 并发预取能力
maintenance_io_concurrency = 200

# ---- 并行查询 ----
max_worker_processes = 16                   # = CPU 核数
max_parallel_workers = 16
max_parallel_workers_per_gather = 4         # 单查询并行度;OLTP 为主建议 2-4
max_parallel_maintenance_workers = 4
min_parallel_table_scan_size = 64MB         # 避免小表滥用并行
min_parallel_index_scan_size = 4MB

# ---- 超时保护(应用兜底)----
statement_timeout = 0                       # 全库默认不设(报表误杀);建议应用/账号级设置,OLTP 30s
idle_in_transaction_session_timeout = 300000    # 5分钟,自动 kill idle in transaction(防膨胀)
lock_timeout = 0                            # DDL 脚本必须显式 SET lock_timeout='10s'
tcp_keepalives_idle = 600
tcp_keepalives_interval = 30
tcp_keepalives_count = 3
```

### 2.6 日志参数

```ini
# ---- 日志收集(统一 csvlog,便于采集分析)----
logging_collector = on
log_destination = 'csvlog'
log_directory = '/data/pg/log'
log_filename = 'postgresql-%Y-%m-%d_%H%M%S.log'
log_rotation_age = 1d
log_rotation_size = 1GB
log_truncate_on_rotation = off
log_min_messages = warning
log_min_error_statement = error

# ---- 慢查询(必配)----
log_min_duration_statement = 1000           # 全公司统一 1s
log_statement = 'none'                      # 禁止 ddl/all 全量记录(靠审计方案补)
log_duration = off

# ---- 运维可观测 ----
log_checkpoints = on
log_connections = on                        # 若量太大可关,改用 pgbouncer 侧观测
log_disconnections = off
log_lock_waits = on                         # 锁等待日志,排查利器
log_temp_files = 0                          # 记录所有临时文件生成(发现 work_mem 不足)
log_autovacuum_min_duration = 600000        # 记录耗时>10min的 autovacuum(评估可调低到1min)
log_replication_commands = on
log_line_prefix = '%m [%p] %q%u@%d %a '     # 时间 进程 用户@库 应用名
log_timezone = 'Asia/Shanghai'
```

### 2.7 统计与安全

```ini
# ---- 统计(pg_stat_statements 必装)----
shared_preload_libraries = 'pg_stat_statements'    # 审计需求加 ,pgaudit
pg_stat_statements.max = 10000
pg_stat_statements.track = all
track_activity_query_size = 4096            # 完整记录长 SQL 文本
track_io_timing = on                        # EXPLAIN (BUFFERS) 与 IO 分析依赖;ESSD 开销可忽略
track_functions = all

# ---- 安全 ----
password_encryption = scram-sha-256         # 禁止 md5
ssl = on
ssl_cert_file = 'server.crt'
ssl_key_file = 'server.key'
# ssl_min_protocol_version = 'TLSv1.2'

# ---- 本地化(建库时 initdb 指定,事后不可改)----
# initdb --encoding=UTF8 --lc-collate=C --lc-ctype=C(或 zh_CN.UTF-8)
timezone = 'Asia/Shanghai'
lc_messages = 'C'
datestyle = 'ISO, YMD'
```

### 2.8 pg_hba.conf 基线

```
# TYPE  DATABASE        USER            ADDRESS                 METHOD
# 本地管理
local   all             postgres                                peer
# 应用账号:仅内网白名单网段,scram-sha-256
hostssl all             +app_readwrite  10.0.0.0/8              scram-sha-256
# 只读账号
hostssl all             +app_readonly   10.0.0.0/8              scram-sha-256
# 流复制(从库/备份)
hostssl replication     replicator      10.0.0.0/8              scram-sha-256
# DBA 运维(堡垒机网段)
hostssl all             +dba_role       <堡垒机网段>/24         scram-sha-256
# 禁止项:
# - 禁止 0.0.0.0/0
# - 禁止 trust / md5 / password 方法
# - 应用账号按库收敛(不用 all),示例交付时细化
```

### 2.9 大数据量与大表专项参数

在基线之上,承载大表(>千万行/20GB,白皮书 5.7 台账库)的实例追加/强化:

```ini
# ---- 统计信息精度(防大表执行计划漂移)----
default_statistics_target = 200       # 默认100;大表复杂查询提升到 200-500
                                        # 代价:ANALYZE 变慢、pg_statistic 变大,按需平衡
                                        # 单列可 ALTER TABLE ... ALTER COLUMN ... SET STATISTICS 500
track_counts = on

# ---- autovacuum 大表强化(在 2.4 基础上)----
autovacuum_vacuum_insert_scale_factor = 0.05   # PG13+:大批量 INSERT(无 UPDATE)也触发 vacuum,
                                                # 防 insert-only 大表冻结年龄/xid 风险
autovacuum_freeze_max_age = 200000000           # 默认2亿;接近时主动 aggressive vacuum,勿调大硬扛
autovacuum_multixact_freeze_max_age = 400000000
# 亿级大表必配表级参数(白皮书 5.4 联动):
#   ALTER TABLE order_detail SET (autovacuum_vacuum_scale_factor = 0.01,
#       autovacuum_vacuum_threshold = 10000, autovacuum_analyze_scale_factor = 0.005);

# ---- 分区表专项 ----
max_locks_per_transaction = 256       # 默认64;分区表单查询/DETACH 持锁远多于普通表,
                                        # 大量分区(>500)必须上调,否则报 out of shared memory
enable_partition_pruning = on         # 默认 on,禁止关闭;新查询 EXPLAIN 验证裁剪(白皮书 5.7.2)
# 分区管理统一 pg_partman;DETACH 维护窗口执行

# ---- 维护任务并行(大表 vacuum/建索引加速)----
max_parallel_maintenance_workers = 4  # 大表 VACUUM/CREATE INDEX 并行,缩短维护窗口
                                        # VACUUM (PARALLEL 4) 按需显式指定

# ---- JIT(OLTP 大库默认关闭)----
jit = off                              # 默认 on 对分析型长查询有益;OLTP 短查询 JIT 编译开销
                                        # 反而增加延迟,交易库统一 off,报表库可 on

# ---- work_mem 大查询(会话级,勿全局拉高)----
# work_mem 基线保持 8-32MB;大报表 SQL 会话级:
#   SET work_mem = '256MB'; ... ; RESET work_mem;
# 全局调大 = 每连接每算子一份,是 PG 内存事故常见来源
```

配套要点:
- 大表膨胀监控(`pg_stat_user_tables.dead_tup` 比率、`last_autovacuum` 时效)纳入巡检,膨胀 > 30% 安排 pg_repack(白皮书 5.7.2 联动);
- `default_statistics_target` 提升后对高频大表立即手动 `ANALYZE` 一次;
- 分区数量与 `max_locks_per_transaction` 联动评估,分区滚动保留 <= 36 个月为宜。

### 2.10 高并发专项参数(秒杀/午晚高峰场景追加)

在基线之上,高并发交易库(P0)追加/强化以下参数;变更需压测验证:

```ini
# ---- 连接与进程模型(PG 高并发第一瓶颈)----
# max_connections 严守档位(S200/M500/L1000),高并发不够连接的解法是 PgBouncer multiplexing,
# 禁止上调 max_connections 硬扛(进程模型下上千连接 = 调度灾难)
superuser_reserved_connections = 10          # 保持,运维通道预留
# PgBouncer 部署参数(独立组件,transaction 模式):
#   default_pool_size = 40                   # 每库后端连接数(经验起点)
#   max_client_conn = 10000                  # 前端可承接的应用连接
#   pool_mode = transaction                  # 必须 transaction;session 特性需求走独立池
#   query_wait_timeout = 120                 # 池等待上限,超时报错让应用降级而非无限堆积

# ---- WAL 与提交路径(单写进程吞吐核心)----
commit_delay = 1000                           # 微秒;组提交等待窗口,凑批提交减少 fsync 次数
                                             # 仅 commit_siblings 以上并发时生效——低并发不增加延迟,
                                             # 高并发下用微延迟换吞吐(需压测确认收益)
commit_siblings = 5                           # 并发事务 >= 5 时才启用 commit_delay
wal_buffers = 64MB                            # 基线已设;高并发写入确认足够
wal_writer_flush_after = 1MB                  # wal writer 批量刷盘,平滑 IO
synchronous_commit = on                       # P0 保持 on(或 remote_apply);
                                             # 确有吞吐瓶颈且业务容忍 3 倍 fsync 间隔丢秒级数据
                                             # 的非资金库,可评审后 off(默认 wal_writer_delay=200ms)

# ---- Checkpoint 平滑(高峰写入不突刺)----
checkpoint_timeout = 15min                    # 基线已设;高并发档确认不被 max_wal_size 提前触发
max_wal_size = 16GB                           # 高并发档加大(基线4-16G按档),拉长检查点间隔
checkpoint_flush_after = 256kB                # 检查点平滑刷盘
checkpoint_completion_target = 0.9            # 基线已设,高并发必须 0.9
bgwriter_delay = 100ms                        # bgwriter 更勤快,后台匀速刷脏
bgwriter_lru_maxpages = 1000                  # 后台刷脏上限提高,减少 backend 直接刷脏
bgwriter_lru_multiplier = 4.0
bgwriter_flush_after = 256kB

# ---- autovacuum 高并发强化(死元组风暴防护,2.4 基础上)----
autovacuum_vacuum_cost_delay = 0              # 高峰写库建议直接取消限速(ESSD 随机 IO 代价模型
                                             # 已不适配;限速导致 vacuum 跑不过死元组产生速度)
autovacuum_vacuum_cost_limit = 5000           # 配套大幅提高(基线2000)
autovacuum_naptime = 10s                      # 巡检加密(基线30s),死元组更早被发现
autovacuum_vacuum_insert_scale_factor = 0.02  # 高并发 insert-only 场景更早触发(基线0.05)
# 热点更新表(库存/计数)表级再收紧:
#   ALTER TABLE stock_item SET (autovacuum_vacuum_scale_factor = 0.01,
#       autovacuum_vacuum_threshold = 5000, autovacuum_analyze_scale_factor = 0.005);

# ---- 高峰保护(快速失败)----
idle_in_transaction_session_timeout = 60000   # 高峰档收紧到 60s(基线300s),空闲事务秒杀
statement_timeout = 0                         # 全库保持 0,OLTP 账号级设置:
                                             #   ALTER ROLE app_order SET statement_timeout = '10s';
lock_timeout = 0                              # DDL 脚本显式 SET lock_timeout='10s'(白皮书 5.8.5)
deadlock_timeout = 200ms                      # 死锁检测提前(默认1s),高峰快速暴露锁冲突

# ---- 并行与预取 ----
effective_io_concurrency = 200                # 基线已设;ESSD 保持
maintenance_io_concurrency = 200
max_parallel_workers = 16                     # 高并发档占满 worker 池(基线=核数)
```

配套要点:

- **参数组合收益上限约 20-30%**,高并发架构级解法优先级:PgBouncer 接入 > 只读副本分流 > MQ 削峰 > 热点行改造(SKIP LOCKED/分桶/Redis 预扣)> 参数调优;
- `commit_delay` 与 `synchronous_commit=off` 都是"用微小延迟/风险换吞吐"的权衡项,资金相关库禁止 off;
- autovacuum 取消限速后观察 IO 余量(ESSD PL1 需评估是否升级 PL2),死元组速率(`pg_stat_user_tables.n_dead_tup`)与 vacuum 频率纳入高峰监控;
- 大促前必做全链路压测,重点观察:池等待、后端进程数、WAL 写入速率、死元组增速、checkpoint 完成度。

### 2.11 各档位速查表(核心差异项)

| 参数 | S(4C8G) | M(8C16G) | L(16C64G) |
| --- | --- | --- | --- |
| shared_buffers | 2GB | 4GB | 16GB |
| max_connections | 200 | 500 | 1000 |
| work_mem | 8MB | 16MB | 32MB |
| maintenance_work_mem | 512MB | 512MB | 2GB |
| effective_cache_size | 6GB | 12GB | 48GB |
| max_wal_size | 4GB | 4GB | 16GB |
| autovacuum_max_workers | 3 | 4 | 6 |
| max_parallel_workers_per_gather | 2 | 4 | 4 |
| max_worker_processes | 4 | 8 | 16 |
| wal_keep_size | 2GB | 4GB | 8GB |

### 2.12 初始化后必做动作(Checklist)

- [ ] initdb 使用 UTF8 + `LC_COLLATE=C`(或评审确定的 collation),data checksums 开启(`--data-checksums`)
- [ ] 创建 DBA 管理账号(双人分段保管);postgres 超级用户仅限本机 peer
- [ ] 启用 `pg_stat_statements` 并验证采集
- [ ] 创建应用账号并按《PG标准白皮书》5.5 节授权(一应用一账号、最小权限、schema 隔离)
- [ ] 验证备份链路(pgBackRest 全量 + WAL 归档)并完成一次 **PITR 恢复演练**方可交付
- [ ] Patroni 集群:验证一次主动 switchover 与一次 kill -9 主库的自动 failover
- [ ] 接入监控:长事务、xid 年龄、复制延迟、膨胀率、复制槽滞留 WAL、autovacuum 状态
- [ ] 参数文件归档至配置仓库(Git),变更走评审
- [ ] 登记 CMDB:实例角色、版本、规格、所属系统、SLA 等级(P0-P3)

---

## 变更记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| V1.0 | 2026-11-19 | 首版发布 |
