# MySQL 初始化参数清单

> 适用范围:**自建 MySQL 8.0**(阿里云 ECS + Alma Linux 8/9)的初始化交付标准
> 配套文档:《MySQL标准白皮书.md》
> 文档版本:V1.0
> 维护方:Infra / DBA 团队

本清单分两个维度:
- **第一部分:主机初始化**(Alma Linux 操作系统层面)
- **第二部分:数据库参数初始化**(my.cnf,按规格分级)

> 使用阿里云 RDS 的实例不适用本清单主机部分,RDS 参数以控制台"参数模板"统一管理,取值可参考第二部分。

---

## 第一部分:主机初始化(Alma Linux)

### 1.1 基线环境

| 项目 | 标准 |
| --- | --- |
| OS 版本 | Alma Linux 8.9+ / 9.x(内核 4.18+ / 5.14+) |
| 部署形态 | 专机专用,禁止与应用混部 |
| 磁盘 | ESSD PL1 起步,核心库 ESSD PL2/PL3;数据盘独立挂载 `/data` |
| 文件系统 | **XFS**(推荐)或 ext4;挂载选项 `noatime,nodiratime` |
| SWAP | 保留但降低使用倾向(swappiness=1),内存充足时优先物理内存 |

### 1.2 内核参数(`/etc/sysctl.d/99-mysql.conf`)

```ini
# ---- 内存与 Swap ----
vm.swappiness = 1                          # 尽量避免 swap,swap 换页会造成 MySQL 性能抖动
vm.dirty_ratio = 10                        # 脏页比例上限,防止回写突刺
vm.dirty_background_ratio = 5
vm.overcommit_memory = 1                   # 允许适量 overcommit,避免 fork/大内存分配失败
vm.nr_hugepages = <按1.3节计算>            # 可选:启用大页时设置

# ---- 文件句柄与 inode ----
fs.file-max = 2097152                      # 系统级最大文件句柄
fs.nr_open = 2097152
fs.aio-max-nr = 1048576                    # InnoDB 原生 AIO 需要

# ---- 网络核心参数 ----
net.core.somaxconn = 65535                 # listen 队列深度,防止高峰连接排队被拒
net.core.netdev_max_backlog = 65535        # 网卡接收队列
net.core.rmem_max = 16777216               # socket 读缓冲上限 16MB
net.core.wmem_max = 16777216               # socket 写缓冲上限 16MB
net.ipv4.tcp_rmem = 4096 87380 16777216
net.ipv4.tcp_wmem = 4096 87380 16777216

# ---- TCP 连接与端口 ----
net.ipv4.ip_local_port_range = 1024 65535  # 扩大本地端口范围(高并发短连接)
net.ipv4.tcp_max_syn_backlog = 65535       # SYN 半连接队列
net.ipv4.tcp_tw_reuse = 1                  # TIME_WAIT 复用(仅客户端侧有意义,服务端无害)
net.ipv4.tcp_fin_timeout = 30              # 加快 FIN_WAIT 回收
net.ipv4.tcp_keepalive_time = 600          # TCP keepalive 探测起始时间
net.ipv4.tcp_keepalive_intvl = 30
net.ipv4.tcp_keepalive_probes = 3
net.ipv4.tcp_slow_start_after_idle = 0     # 禁用空闲后慢启动,避免长连接吞吐抖动
net.ipv4.tcp_mtu_probing = 1               # 云环境建议开启 MTU 探测
net.ipv4.ip_forward = 0                    # 数据库服务器禁止转发
net.ipv4.icmp_echo_ignore_broadcasts = 1   # 安全加固
```

生效方式:`sysctl --system`,并将文件纳入配置管理(Ansible)基线。

### 1.3 大页与透明大页(THP)

```bash
# 透明大页必须关闭(会引起内存整理导致的延迟毛刺)
echo never > /sys/kernel/mm/transparent_hugepage/enabled
echo never > /sys/kernel/mm/transparent_hugepage/defrag
# 写入 /etc/rc.local 或通过 systemd unit / tuned 固化
```

可选:静态大页(HugePages),仅 32G 以上内存实例考虑:

- 计算方式:`vm.nr_hugepages = innodb_buffer_pool_size / 2MB × 1.05`(预留 5% 余量)
- 例:buffer pool = 48G → `24576 × 1.05 ≈ 25805`
- 启用后需同步设置 `large_pages = ON`(见第二部分)及 memlock 限制。

### 1.4 资源限制(`/etc/security/limits.d/99-mysql.conf`)

```ini
mysql  soft  nofile  1048576
mysql  hard  nofile  1048576
mysql  soft  nproc   65535
mysql  hard  nproc   65535
mysql  soft  memlock unlimited    # 仅启用静态大页时需要
mysql  hard  memlock unlimited
```

同时确认 systemd 服务覆盖(`/etc/systemd/system/mysqld.service.d/limits.conf`):

```ini
[Service]
LimitNOFILE=1048576
LimitNPROC=65535
```

### 1.5 磁盘与 IO

| 项目 | 标准 |
| --- | --- |
| IO 调度器 | ESSD(NVMe 虚拟化)设为 `none`;virtio-blk 设为 `noop` |
| 挂载 | `/data` 独立挂载,`noatime,nodiratime`,XFS 建议加 `allocsize=16m` |
| 目录规划 | `/data/mysql/data`(数据)、`/data/mysql/binlog`(binlog)、`/data/mysql/log`(错误/慢日志)、`/data/mysql/tmp`(tmpdir)、`/backup`(备份,独立挂载点更佳) |
| 预检 | 交付前 `fio` 压测 4K 随机读写,记录 IOPS/延迟基线存档 |

```bash
# IO 调度器设置示例(需固化到 udev 规则)
echo none > /sys/block/nvme0n1/queue/scheduler
```

### 1.6 系统服务与安全

| 项目 | 标准 |
| --- | --- |
| 时间同步 | chronyd 强制开启,使用阿里云 NTP(`ntp.cloud.aliyuncs.com`);**数据库主从时钟漂移 > 500ms 必须告警**(MGR/半同步对时钟敏感) |
| tuned | `tuned-adm profile throughput-performance`,并叠加禁用 THP 的自定义 profile |
| 防火墙 | firewalld 放行 3306(仅内网白名单网段);禁止公网映射 |
| SELinux | 保持 Enforcing,MySQL 数据目录打标签 `semanage fcontext`;确需 Permissive 需安全团队审批并登记 |
| 关闭服务 | 关闭不必要服务(cups、avahi 等);禁止安装图形界面 |
| SSH | 仅堡垒机跳转,禁止密码登录,禁止 root 直登 |
| 监控 agent | 安装云监控 agent + node_exporter(9100),纳入统一监控 |

### 1.7 主机初始化验收 Checklist

- [ ] sysctl 参数全部生效且固化(`/etc/sysctl.d/99-mysql.conf`)
- [ ] THP 关闭且重启后仍关闭
- [ ] limits 生效(`su - mysql -c 'ulimit -n'` = 1048576)
- [ ] chronyd 同步正常(`chronyc tracking` offset < 10ms)
- [ ] 磁盘挂载/调度器/分区符合规划,fio 基线已存档
- [ ] 防火墙、SELinux、堡垒机访问验证通过
- [ ] 监控 agent 上线,告警联调完成

---

## 第二部分:数据库参数初始化(my.cnf)

### 2.1 规格分级说明

参数按内存规格给出三档基线,交付时按实际 ECS 规格选择,**buffer pool 一般取物理内存的 50%-70%**:

| 档位 | 规格 | innodb_buffer_pool_size |
| --- | --- | --- |
| S(一般业务) | 4C8G | 4G |
| M(重要业务) | 8C16G | 10G |
| L(核心交易) | 16C64G | 40G |

### 2.2 基础参数

```ini
[mysqld]
# ---- 基础 ----
server_id        = <末两段IP数字,全局唯一>
port             = 3306
datadir          = /data/mysql/data
socket           = /data/mysql/mysql.sock
tmpdir           = /data/mysql/tmp
user             = mysql
character_set_server     = utf8mb4
collation_server         = utf8mb4_0900_ai_ci
skip_name_resolve        = ON               # 权限表只允许 IP,避免 DNS 解析抖动
default_time_zone        = '+08:00'
explicit_defaults_for_timestamp = ON
lower_case_table_names   = 1                # 初始化前定死,初始化后不可改
sql_mode = 'STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'
max_allowed_packet       = 64M
open_files_limit         = 1048576
```

### 2.3 连接与会话

```ini
# ---- 连接 ----
max_connections          = 2000        # S档可降至1000;配合连接池,避免无限上调
max_connect_errors       = 1000000     # 云内网环境放宽,防止网络抖动误封
wait_timeout             = 600         # 空闲连接10分钟回收(应用连接池需 < 此值)
interactive_timeout      = 600
connect_timeout          = 10
thread_cache_size        = 200         # 减少线程频繁创建销毁
table_open_cache         = 8192        # 建议 >= 并发访问表数;S档4096
table_definition_cache   = 4096
```

### 2.4 InnoDB 核心参数

```ini
# ---- InnoDB Buffer Pool ----
innodb_buffer_pool_size        = 4G        # S档4G / M档10G / L档40G,取内存50%-70%
innodb_buffer_pool_instances   = 4         # pool >= 8G 时设为8;降低互斥竞争
innodb_buffer_pool_dump_at_shutdown  = ON  # 重启快速预热
innodb_buffer_pool_load_at_startup   = ON

# ---- InnoDB 持久性(核心交易库,双1,不可妥协)----
innodb_flush_log_at_trx_commit = 1         # RPO=0 必须;非核心只读副本可放宽为2
sync_binlog                    = 1
innodb_flush_method            = O_DIRECT
innodb_doublewrite             = ON        # 8.0.30+ 默认 ON,禁止关闭换性能

# ---- InnoDB Redo(8.0.30+ 新参数)----
innodb_redo_log_capacity       = 2G        # 写压力大可调到4G-8G(原 log_file_size 组合已废弃)

# ---- InnoDB IO ----
innodb_io_capacity             = 2000      # ESSD PL1:4000;PL2/PL3:8000-16000,按fio实测调整
innodb_io_capacity_max         = 4000      # 对应设为 io_capacity 的 2 倍
innodb_read_io_threads         = 8
innodb_write_io_threads        = 8

# ---- InnoDB 行为 ----
innodb_file_per_table          = ON        # 必须,独立表空间便于空间回收与单表备份
innodb_autoinc_lock_mode       = 2         # 交错模式,配合 row 格式 binlog
innodb_lock_wait_timeout       = 30        # 避免长锁等待堆积;业务应更低(应用层控制)
innodb_rollback_on_timeout     = ON        # 锁超时回滚整个事务,避免半提交状态
innodb_print_all_deadlocks     = ON        # 死锁全量记录到错误日志
innodb_online_alter_log_max_size = 1G      # 在线DDL安全阀
innodb_temp_data_file_path     = ibtmp1:12M:autoextend:max:10G   # 限制临时表空间防打爆磁盘
```

### 2.5 Binlog 与复制(高可用红线)

```ini
# ---- Binlog ----
log_bin                      = /data/mysql/binlog/mysql-bin
binlog_format                = ROW          # 必须 ROW
binlog_row_image             = FULL         # 除非明确优化诉求,保持 FULL 保数据完整
binlog_expire_logs_seconds   = 604800       # 保留7天,与备份策略配套
binlog_cache_size            = 4M
max_binlog_size              = 1G
binlog_transaction_dependency_tracking = WRITESET   # 提升从库并行回放能力

# ---- GTID(必须开启,切换/重建依赖)----
gtid_mode                    = ON
enforce_gtid_consistency     = ON

# ---- 主库复制可靠性 ----
rpl_semi_sync_master_enabled           = ON   # 半同步,核心库必开
rpl_semi_sync_master_timeout           = 1000 # 1s,超时降级为异步(告警必须监控降级事件)
rpl_semi_sync_master_wait_for_slave_count = 1

# ---- 从库(若本实例为从库)----
rpl_semi_sync_slave_enabled    = ON
read_only                    = ON
super_read_only              = ON          # 8.0 从库必须开启,防误写
relay_log_recovery           = ON          # 崩溃后自动重建 relay log
slave_parallel_type          = LOGICAL_CLOCK
slave_parallel_workers       = 8           # 按 CPU 核数调整,4C 设 4
slave_preserve_commit_order  = ON
# ---- MGR 部署时追加 ----
# transaction_write_set_extraction = XXHASH64
# group_replication_* 参数按《MySQL标准白皮书》第3.3节配置
```

### 2.6 日志参数

```ini
# ---- 错误日志 ----
log_error                    = /data/mysql/log/error.log
log_error_verbosity          = 2

# ---- 慢查询日志(必开)----
slow_query_log               = ON
slow_query_log_file          = /data/mysql/log/slow.log
long_query_time              = 1            # 全公司统一 1s
log_queries_not_using_indexes = ON          # 记录未走索引SQL(治理依据)
log_throttle_queries_not_using_indexes = 60 # 每分钟最多记60条,防日志暴涨
min_examined_row_limit       = 100
log_slow_admin_statements    = ON
log_slow_replica_statements  = ON           # 从库也记录回放慢SQL

# ---- 通用日志 ----
general_log                  = OFF          # 默认关闭,排查问题时临时开启
```

### 2.7 其他与安全

```ini
# ---- 性能与统计 ----
performance_schema           = ON           # 8.0 默认开,保留(慢查询/锁分析依赖)
innodb_monitor_enable        = all          # 可选,核心库建议开启全量 Innodb 指标

# ---- 安全 ----
local_infile                 = OFF          # 禁止 LOAD DATA LOCAL,防文件窃取
skip_ssl                     = 0            # 启用 SSL;客户端强制走内网加密可选
# require_secure_transport   = ON           # 内网全加密时开启,需评估客户端兼容性
default_authentication_plugin = caching_sha2_password  # 8.0 默认,禁止回退 mysql_native_password

# ---- 资源保护 ----
max_execution_time           = 30000        # SELECT 默认最长30s(可按业务在会话级覆盖)
```

### 2.8 高并发专项参数(秒杀/午晚高峰场景追加)

在 2.2-2.7 基线之上,高并发交易库(P0)追加以下参数;参数变更需在压测验证后生效:

```ini
# ---- 组提交聚合(高并发写入吞吐核心)----
binlog_group_commit_sync_delay          = 500      # 微秒;binlog 提交前等待聚合
                                                    # 高并发下用微小延迟换组提交批量,吞吐显著提升
binlog_group_commit_sync_no_delay_count = 8        # 凑够 8 个事务立即提交,不必等满 delay

# ---- 并行复制(从库追得上高峰写入)----
binlog_transaction_dependency_tracking = WRITESET  # 基线已设;高峰写库必须,从库并行回放
slave_parallel_workers                 = 16        # 高并发档:16;从库回放能力决定读写分离上限
slave_parallel_type                    = LOGICAL_CLOCK
slave_preserve_commit_order            = ON

# ---- InnoDB 写入路径 ----
innodb_redo_log_capacity    = 8G        # 高并发档加大(基线 2-4G),削平 checkpoint 高峰刷盘
innodb_log_buffer_size      = 64M       # 默认16M,大事务/高频写防 log buffer 等待
innodb_flush_neighbors      = 0         # SSD/ESSD 必设 0,避免无效邻居刷盘
innodb_doublewrite_pages    = 128       # 并行双写页(8.0.24+),降低双写队列等待
innodb_page_cleaners        = 8         # 与 buffer_pool_instances 一致,后台刷脏并行
innodb_thread_concurrency   = 0         # 保持 0(现代 CPU 与快盘下限制并发反而劣化)
innodb_adaptive_hash_index  = OFF       # 高并发等值查询热点下 AHL 闩锁竞争明显,压测决定

# ---- 连接与会话保护 ----
max_connections      = 3000             # 高并发档上限;超出走代理/只读扩展,禁止继续上调
max_user_connections = 2500             # 应用账号限流,防单应用拖垮实例(预留 500 给运维/同步)
thread_cache_size    = 300              # 高峰新建连接风暴时降低线程创建开销
max_execution_time   = 10000            # 高并发库收紧到 10s(基线30s),快速失败保护实例
```

配套要点:

- **连接数不够的优先解法是数据库代理(RDS Proxy/ProxySQL)+ 只读扩展**,不是调大 max_connections;
- `binlog_group_commit_sync_delay` 会增加单事务提交延迟(百微秒级),OLTP 低延迟敏感库需压测权衡后启用;
- AliSQL/Percona 线程池(thread pool)在连接数 > 2000 时收益明显,自建使用 Percona Server 可开启 `thread_handling = pool-of-threads`,云上 RDS 依赖内核内置能力。

### 2.9 大数据量与大表专项参数

在基线之上,承载大表(>千万行/20GB,白皮书 5.6 台账库)的实例追加/强化:

```ini
# ---- 统计信息(大表优化器的生命线)----
innodb_stats_persistent             = ON       # 8.0 默认;持久化统计,重启不丢
innodb_stats_persistent_sample_pages = 200     # 默认20对大表分布采样不足,执行计划易漂移;
                                                # 超大表可对单表 SET GLOBAL 或表级 ANALYZE 提高
                                                # 表级:ANALYZE TABLE t; 或建表时 STATS_PERSISTENT=1 STATS_AUTO_RECALC=1

# ---- Purge(大表删除/归档后的清理能力)----
innodb_purge_threads                = 4        # 默认4;归档任务频繁 DELETE 后 purge 队列堆积,
                                                # 监控 history list length,> 100万 告警(此时勿开新归档)
innodb_max_purge_lag                = 1000000  # purge 积压超限时延迟 DML(保护 undo,防延迟滚雪球);
                                                # 设 0 表示不限(一般业务保持 0,大归档库设值)

# ---- 内存中间结果(大查询排序/聚合,按会话级评估,勿全局拉高)----
sort_buffer_size                    = 2M       # 保持小值!全局调大是内存陷阱(每连接每排序一份)
tmp_table_size                      = 64M      # 内存临时表上限;超限落盘
max_heap_table_size                 = 64M      # 与 tmp_table_size 取小者生效
                                                    # 大报表 SQL 需要更高时:会话级 SET,用完即还原

# ---- 在线 DDL(大表变更安全阀)----
innodb_ddl_threads                  = 4        # 8.0.27+ 并行DDL(建索引/重建),大表加速
lock_wait_timeout                   = 60       # DDL 等元数据锁上限,防止 DDL 排队堵塞后续全部查询
                                                        # 大表 DDL 一律 pt-osc/gh-ost(白皮书 5.3),
                                                        # 原生 online DDL 仅限低风险变更并指定 ALGORITHM=INPLACE

# ---- 大表写入放大控制 ----
innodb_change_buffering             = all      # ESSD 上收益有限可 none;唯一索引用 none 减少合并开销
innodb_flush_neighbors              = 0        # 基线已设;大表随机写必须 0
```

配套要点:
- **大表问题优先靠架构解决**(分区/归档/汇总表,白皮书 5.6),参数只做兜底;
- `history list length`、内存临时表落盘率(`Created_tmp_disk_tables` 比率)纳入监控;
- 归档执行期间观察主从延迟与 purge 队列,pt-archiver 批次参数见白皮书 5.6.3。

### 2.10 各档位速查表(核心差异项)

| 参数 | S(4C8G) | M(8C16G) | L(16C64G) |
| --- | --- | --- | --- |
| innodb_buffer_pool_size | 4G | 10G | 40G |
| innodb_buffer_pool_instances | 4 | 8 | 8 |
| max_connections | 1000 | 2000 | 3000 |
| table_open_cache | 4096 | 8192 | 16384 |
| innodb_redo_log_capacity | 2G | 2G | 4G |
| innodb_io_capacity / max | 2000/4000 | 4000/8000 | 8000/16000 |
| slave_parallel_workers | 4 | 8 | 16 |

### 2.11 初始化后必做动作(Checklist)

- [ ] 修改/删除默认账号,root 仅限 localhost;创建 DBA 管理账号(双人分段保管)
- [ ] `validate_password` 组件启用,密码复杂度策略 = MEDIUM 以上
- [ ] 创建应用账号并按《MySQL标准白皮书》5.4 节授权(一应用一账号、最小权限)
- [ ] 验证备份链路(xtrabackup 全量 + binlog 归档)并完成一次**恢复演练**方可交付
- [ ] 接入监控:慢查询、复制延迟、`rpl_semi_sync` 降级事件、磁盘水位
- [ ] 参数文件归档至配置仓库(Git),变更走评审
- [ ] 登记 CMDB:实例角色、版本、规格、所属系统、SLA 等级(P0-P3)

---

## 变更记录

| 版本 | 日期 | 说明 |
| --- | --- | --- |
| V1.0 | 2026-11-19 | 首版发布 |
