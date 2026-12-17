# PostgreSQL 数据库开发规约(餐饮版)

> 层级:**PG 引擎专属开发规约**(承接《通用数据库标准》V1.1 第 0.1/1.6 节)
> 来源:以《阿里巴巴 Java 开发手册》MySQL 章节条款为底本,结合 PostgreSQL 特性与餐饮龙头业务特性改编
> 文档版本:V1.1(4 章扩为 Python/Java/Go 三栈数据访问层规约)
> 维护方:Infra / DBA 团队
> 生效日期:2026-12-10
> 适用范围:所有使用 PG(标准版本以《PG 标准白皮书》为准)的项目与供应商交付物,覆盖 Python / Java / Go 三栈数据访问层

**条款分级与来源标记**:
- 【强制】/【推荐】/【参考】:沿用阿里手册分级,条款内容已按 PG 特性适配(非原文照抄,适配点已注明);
- 【PG-强制】/【PG-推荐】:PostgreSQL 引擎特性带来的必要条款(MVCC、大小写、连接代价等);
- 【餐饮-强制】/【餐饮-推荐】:连锁餐饮业务特性条款,与《MySQL 数据库开发规约(餐饮版)》对齐;
- 与《通用数据库标准》冲突处,以《通用数据库标准》V1.1 为准(主键、类型、方言 SQL、引擎特性评审)。

---

## 一、建表规约

### 1.1 通用条款(阿里底本 · PG 适配)

1. 【强制】表达是与否概念的字段,使用 `is_xxx` 命名;PG 下类型用原生 `boolean`(PG 的 boolean 是 SQL 标准类型,MySQL 侧等价为 tinyint(1),两者互译无损)。
   正例:逻辑删除字段 `is_deleted boolean NOT NULL DEFAULT false`。
2. 【强制】表名、字段名必须使用小写字母或数字,**禁止数字开头,禁止两个下划线中间只出现数字**。
   **PG 特别说明**:PG 对未加引号的标识符自动折叠为小写;一旦使用引号创建了大写/混合大小写标识符,后续所有 SQL 必须永远带引号,是可移植性的天敌——**一律小写、禁止带引号创建标识符**,从源头规避。
   正例:`aliyun_admin`,`rdc_config`,`level3_name`
   反例:`"AliyunAdmin"`(带引号的混合大小写)
3. 【强制】表名不使用复数名词。
4. 【强制】禁用保留字(PG 保留字列表与 MySQL 不同,如 `user`、`order`、`check`、`default` 在 PG 中保留或半保留,建表前需对照 PG 官方保留字表)。
5. 【强制】索引命名:主键 `pk_字段名`;唯一索引 `uk_字段名`;普通索引 `idx_字段名`(与 MySQL 版统一,便于跨栈协作)。
6. 【强制】小数类型用 `numeric`(PG 中 `decimal` 是 `numeric` 的别名,两者等价;团队统一写 `numeric`),**禁止 `float`/`double precision`**。
7. 【强制】长度几乎相等的字符串使用 `char(n)` 定长类型。
8. 【强制】变长字符串统一使用 `varchar(n)` 或 `text`:PG 的 `text` 与 `varchar` 性能完全一致、无 5000 上限概念,长文本直接 `text`,**无需像 MySQL 那样拆独立表**(PG 大字段 TOAST 机制自动行外存储,不影响同表其它字段的索引效率)。
   说明:此条与 MySQL 版第 8 条的差异属引擎实现差异,不违反可移植性——MySQL 侧建表时按其规则拆表,PG 侧同构表可直接 text。
9. 【强制】表必备三字段:`id`, `gmt_create`, `gmt_modified`。
   说明:`id` 主键 `bigint`,单表自增可用 `GENERATED ALWAYS AS IDENTITY`(SQL 标准语法,勿用 PG 老式 `serial`);分布式/分片场景按《通用数据库标准》1.6.1 用应用层雪花 ID。两时间字段为 `timestamp(0)`(不带时区,时区在应用层处理,见《通用数据库标准》1.6.3),由应用层赋值。
10. 【推荐】表名加上"业务名称_表的作用",如 `alipay_task` / `trade_config`。
11. 【推荐】库名与应用名称尽量一致。
12. 【推荐】修改字段含义或追加状态取值时,及时更新字段注释(`COMMENT ON COLUMN`,PG 注释是独立 DDL 语句)。
13. 【推荐】字段允许适当冗余以提高查询性能,冗余字段必须:(1)不是频繁修改的字段;(2)超长文本不冗余。
    正例:菜品类目名称使用频率高、长度短、基本不变,可在关联表冗余,避免 join。
14. 【推荐】单表行数超过 500 万行或单表容量超过 2GB,才考虑分表;预计三年后达不到该级别的,建表时不做拆分。PG 侧拆分优先应用层分片(《通用数据库标准》1.6.11),**禁止用 PG 声明式分区替代应用层分片**。
15. 【参考】选择合适的存储长度:PG 无 unsigned 类型,取值范围校验用 `CHECK`(如 `CHECK (age >= 0 AND age <= 150)`);CHECK 属于通用约束(《通用数据库标准》1.6.4 允许),业务规则仍不得写进 CHECK 表达式。

### 1.2 PG 特性条款

16. 【PG-强制】**类型只用通用集合**:整型、numeric、varchar/char、text、boolean、date、timestamp、jsonb 仅限评审后使用(《通用数据库标准》1.6.2);数组、枚举类型(enum)、范围类型、UUID、网络地址类型等 PG 特有类型**默认禁用**,需走 0.1.3 架构评审。
17. 【PG-强制】**字符集统一 UTF8**(PG 的 UTF8 即 MySQL utf8mb4 的等价物,emoji 可直接存储,无需 MySQL 侧的编码区分)。
18. 【PG-强制】**字符串大小写语义在应用层处理**:PG 字符串比较默认大小写敏感,与 MySQL 默认排序规则(大小写不敏感)行为不同;需要不区分大小写的唯一性/查询(如会员手机号、车牌、券码)在写入时由应用层统一 `lower()`/去空白后存入专用字段,禁止依赖 `citext` 扩展或大小写不敏感排序规则(引擎特性,走评审)。
19. 【PG-推荐】主键默认聚簇顺序注意:PG 索引均为非聚簇,频繁更新的行物理位置变化大;核心表(订单)建议主键用应用层有序 ID(雪花),避免纯随机 UUID 导致索引写放大。

---

## 二、索引规约

### 2.1 通用条款(阿里底本 · PG 适配)

1. 【强制】业务上具有唯一特性的字段(含多字段组合)必须建成唯一索引,不依赖应用层校验防脏数据。
2. 【强制】**超过三个表禁止 join**;join 字段数据类型必须绝对一致;关联字段必须有索引。
3. 【强制】`varchar` 上建索引指定合理长度:PG 语法为 `idx ON t (col varchar_pattern_ops)` 或直接前缀索引,可用 `count(DISTINCT left(列名, 长度)) / count(*)` 评估区分度(同 MySQL 版第 3 条)。
   > 说明:PG 的 B-tree 同样具有最左前缀特性,该条与 MySQL 完全一致。
4. 【强制】页面搜索严禁左模糊/全模糊;全文检索走 ES(《ES 标准白皮书》)。PG 的 `pg_trgm`、全文检索属引擎特性,默认不作为业务方案,走评审。
5. 【推荐】利用索引有序性处理 `order by`,组合索引顺序与排序字段对齐,避免排序节点。
   正例:`WHERE a=? AND b=? ORDER BY c`,索引 `(a, b, c)`。
6. 【推荐】利用覆盖索引避免回表(explain 的 `Index Only Scan`)。
7. 【推荐】超多分页用延迟关联优化 offset 代价:PG 同样是取 offset+N 行丢弃前 offset 行,深分页先定位 id 段再关联,或直接用 keyset 分页(游标,`WHERE id > ? ORDER BY id LIMIT n`,《通用数据库标准》1.6.7)。
8. 【推荐】SQL 性能目标:explain analyze 至少 `Index Scan`/`Index Only Scan` 级别,核心链路达到单行索引匹配;出现 `Seq Scan` 于大表即需整改。
9. 【推荐】组合索引区分度最高的放最左;范围条件与等值条件混合时,等值列前置(`WHERE a>? AND b=?` → 索引 `(b, a)`)。
10. 【推荐】防止隐式类型转换导致索引失效(PG 中字符串与数字比较会直接报错而非静默失效,但 join 两端类型不一致会显著拖慢,建表时类型必须对齐)。
11. 【参考】建索引避免两个极端:一个查询一个索引(宁滥勿缺)、索引拖慢写入一概不建(宁缺勿滥)、抵制唯一索引把唯一性放应用层"先查后插"。

### 2.2 PG 特性条款

12. 【PG-强制】**索引类型只用 B-tree**;GIN/GiST/BRIN/SP-GiST/HASH 及 `CREATE INDEX CONCURRENTLY` 之外的特性属引擎特性:默认禁用,确有需要(如流水表 BRIN 索引、jsonb 查询 GIN)走 0.1.3 架构评审并在台账登记。
    说明:BRIN 对按 `business_date` 追加写入的流水表收益明显,是少数值得主动评审的 PG 特性。
13. 【PG-强制】部分索引(`WHERE` 条件索引)、表达式索引、函数索引默认禁用(《通用数据库标准》1.6.5 红线),需求场景(如仅活跃订单建索引)改为冗余状态字段 + 普通组合索引。
14. 【PG-强制】**线上建索引必须 `CONCURRENTLY`**:PG 普通建索引会锁表写入,高峰期对订单表执行等于生产事故;DBA 变更流程强制检查。
15. 【PG-推荐】PG 无索引条件下 MVCC 更新代价高于 MySQL(见三-16 的 HOT 更新说明):高频更新字段(库存余量)的表,更新相关索引要克制,索引越少 HOT 更新比例越高。

### 2.3 餐饮业务补充

16. 【餐饮-强制】门店维度高频查询统一以 `shop_id` 为首列建联合索引(如 `idx_shop_business_date(shop_id, business_date)`),覆盖"某店某日"查询。
17. 【餐饮-推荐】午晚市高峰前置检查:核心链路(下单、支付、核销)SQL 上线前必须 `explain analyze` 评审,禁止 Seq Scan 与大结果排序。

---

## 三、SQL 语句规约

### 3.1 通用条款(阿里底本 · PG 适配)

1. 【强制】不要用 `count(列名)` 或 `count(常量)` 替代 `count(*)`(PG 与 MySQL 行为一致,`count(*)` 为标准语法)。
2. 【强制】`count(DISTINCT col)` 计算除 NULL 外的不重复行数;`count(DISTINCT col1, col2)` 中一列全为 NULL 则整体返回 0(PG 语法为 `count(DISTINCT (col1, col2))`,行语义与 MySQL 版一致)。
3. 【强制】某列全为 NULL 时,`count(col)` 返回 0 但 `sum(col)` 返回 NULL。
   正例(PG 写法,标准函数):`SELECT COALESCE(SUM(g), 0) FROM t;`
   说明:MySQL 方言 `IF()`/`ISNULL()` 在 PG 中不存在,**统一用标准函数 `COALESCE()`**;`IFNULL` 同理禁用。
4. 【强制】判空使用标准语法 `IS NULL` / `IS NOT NULL`(**MySQL 的 `ISNULL()` 函数在 PG 不存在**,禁止使用);NULL 与任何值比较结果为 UNKNOWN,三值逻辑同 MySQL 版第 4 条。
5. 【强制】分页查询 count 为 0 直接返回,不执行后续分页语句。
6. 【强制】**不得使用外键与级联**,外键概念在应用层解决(PG 外键虽不阻塞读,但影响写入吞吐、加剧锁队列,且违反可移植性基线,统一禁用)。
7. 【强制】**禁止存储过程、触发器、函数、规则(RULE)**(《通用数据库标准》1.6.8 全栈红线;PG 的 PL/pgSQL、触发器、`CREATE RULE` 均在内)。
8. 【强制】数据订正先 select 确认无误再执行;生产订正走 DBA 变更流程。
9. 【推荐】`IN` 集合元素控制在 1000 个以内(PG 对超长 IN 列表同样有解析与计划开销)。
10. 【强制·可移植红线】**禁用 PG 方言语法作为业务 SQL**:`ON CONFLICT ... DO UPDATE`(UPSERT)、`RETURNING`、`INSERT ... OVERRIDING`、`DISTINCT ON`、`LATERAL`、`::` 类型转换、`ILIKE`、`::jsonb` 操作符等;等价语义用"先查后写 + 唯一约束兜底"在应用层实现(《通用数据库标准》1.6.6)。
    说明:窗口函数(三库通用)、`COALESCE`、`CASE WHEN`、CTE(`WITH`)属标准 SQL,可用。
11. 【参考】`TRUNCATE TABLE` 无事务、不走 MVCC 可见性检查、不可回滚,禁止在业务代码中使用(PG 中 TRUNCATE 同样危险,且会连带刷新依赖统计)。

### 3.2 PG 特性条款

12. 【PG-强制】**事务必须短小,严禁长事务**:PG 的 MVCC 依赖 VACUUM 回收死元组,长事务(含"事务开启后空闲"状态)会阻塞 VACUUM,导致表膨胀、事务 ID 回卷风险。应用框架必须配置 `idle_in_transaction_session_timeout`(白皮书标准参数),代码中禁止"开事务后做远程调用再提交"。
13. 【PG-强制】**批量写入使用 COPY 或批量 INSERT**(`executemany`/多值 VALUES),禁止循环逐行 INSERT:PG 单语句解析代价高、每行一次往返的写入模式在高峰期会打爆连接与 WAL;日结对账、积分汇总类批量任务统一 COPY。
14. 【PG-强制】**连接必须走连接池**:PG 的后端进程模型使每个连接的内存与调度代价远高于 MySQL,应用一律经连接池(框架内置池或 pgbouncer,按白皮书配置),禁止无池直连、禁止每请求新建连接。
15. 【PG-推荐】**避免高频小更新触发非 HOT 更新**:同表上被更新字段若无索引变化则 HOT 生效;频繁 UPDATE 的字段(库存、次数)所在的表要评估"每次 UPDATE 都重建索引"的代价,方案优先"扣减合并"(内存累计、批量落库)。
16. 【PG-推荐】`prepareThreshold`/预计划注意:SQL 文本变化频繁的动态查询保持字面参数绑定,避免生成海量执行计划;同时防"自定义计划"对倾斜参数(某大店/某小店)选错索引,核心链路 SQL 必要时用 `pg_hint_plan` 属引擎特性(评审后使用)。

### 3.3 餐饮业务补充

17. 【餐饮-强制】**高峰期禁令**:每日 11:00-13:30、17:00-20:30 禁止批量订正、大事务、报表全表扫描;日结、对账、积分汇总按 `business_date` 在闭店窗口由调度平台统一下发,禁止应用自起定时任务直连生产库。
18. 【餐饮-强制】**库存/次数扣减防超卖**:`UPDATE ... SET stock = stock - N WHERE id=? AND stock >= N` 条件更新并检查 affected rows,禁止"先查后改"裸写;PG 行锁同样遵循"后到者排队",扣减热点行在应用层合并扣减请求,避免单行锁队列拖垮高峰吞吐。
19. 【餐饮-强制】**状态推进乐观并发**:`UPDATE ... SET status=新 WHERE id=? AND status=旧`,防退单与出餐并发覆盖。
20. 【餐饮-强制】**事务边界短小**:点单-支付核心事务内禁止外部 HTTP(外卖平台、支付渠道、短信),外部调用移出事务,采用"本地状态表 + 重试/补偿";此条与 PG-12 的长事务禁令双重约束,PG 下违规的代价是表膨胀而非仅锁等待。
21. 【餐饮-推荐】幂等设计:支付回调、退款、券核销以唯一索引(交易号/核销码)为幂等边界,重复请求返回原结果而非报错(禁用 `ON CONFLICT` 实现,先查后写)。
22. 【餐饮-推荐】总部跨店统计(经营日报、菜品销量排行)禁止直连在线库聚合,走 Doris 报表链路(《Doris 标准白皮书》)。
23. 【餐饮-强制】**金额字段统一**:后缀 `_amt`,类型 `numeric(12,2)`,禁止 float/double;优惠分摊尾差应用层归集。

---

## 四、ORM 与数据访问层规约(Python / Java / Go)

> 本章按公司技术栈与供应商常见交付栈分三小节。三栈共用的通用条款(源自阿里手册 ORM 章,已在各栈中等价落实)为:
> **① 显式字段列表禁止 `SELECT *`;② 一律绑定参数防注入,禁止字符串拼接 SQL;③ 更新必须同步维护 `gmt_modified`;④ 查询结果映射到明确的模型/DTO,禁止裸 Map/dict 对外暴露;⑤ 禁止"大而全"全字段覆盖更新,只更新有改动的字段;⑥ 控制事务范围,事务内禁外部调用(见三-20);⑦ 统一分页封装(count=0 直接返回),项目内复用不重复造轮子。**
> 以下各栈条款是在通用条款之上的 PG 特化与加码。

### 4.1 Python(SQLAlchemy)

与《MySQL 数据库开发规约(餐饮版)》第四章同源,以下为 PG 差异点。

1. 【PG-强制】驱动与方言:统一使用 SQLAlchemy + `psycopg`(连接池参数按《PG 标准白皮书》客户端规范),禁止应用代码绕过 ORM 直接拼接驱动层 SQL;`text()` 语句中的绑定占位符统一 `:name` 风格,便于跨 MySQL/PG 复用同一模板。
2. 【PG-强制】**ORM 层禁用 PG 方言 API**:`insert().on_conflict_do_update()`、`insert().returning()`、`dialect` 私有表达式等默认禁用;需要获取自增 id 时用 `GENERATED ALWAYS AS IDENTITY` 主键回填(ORM flush 后自动获取,属标准能力)。
3. 【PG-强制】批量写入统一走 `session.execute(insert(Model), list_of_dicts)` 批量语法或 COPY 工具类(项目内复用,不重复造轮子),禁止循环 `session.add()` 逐行 flush。
4. 【PG-推荐】模型属性与字段映射、`is_xxx` 布尔映射规则与 MySQL 版一致(`mapped_column("is_deleted")`);boolean 类型在两库间由 SQLAlchemy 方言自动适配,模型代码保持同构,便于将来更换底层引擎。
5. 【PG-推荐】session 生命周期绑定请求/事务边界,禁止跨请求持有 session(防长事务与连接泄漏);框架统一配置 `idle_in_transaction_session_timeout` 与语句超时。

### 4.2 Java(MyBatis / MyBatis-Plus / JPA)

> 供应商 Java 交付物按本节验收;阿里手册 ORM 章原文即以 MyBatis 为背景,通用条款(显式字段、`#{}` 绑定禁 `${}`、resultMap 显式映射等)直接适用,此处只列 PG 特化。

1. 【PG-强制】驱动统一 `postgresql`(JDBC),**连接池统一 HikariCP** 并设置:`maximumPoolSize` 按白皮书容量评估(默认起步 ≤ 20/实例),`maxLifetime` < PG 侧 `idle_in_transaction_session_timeout` 与防火墙空闲超时,防止借出已断连的连接;禁止每次请求新建 Connection。
2. 【PG-强制】MyBatis 中 `#{}` 与 `${}` 的红线在 PG 同样成立:`#{}` 走 PreparedStatement 绑定,`${}` 是文本替换即注入点,除 `ORDER BY` 列名等白名单场景(需评审+校验器)外一律禁止。
3. 【PG-强制】**禁用 MyBatis-Plus / JPA 方言能力**:`saveOrUpdate`(PG 底层走 `ON CONFLICT`)、`@KeyGen` 序列策略、分页插件 `optimizeCountSql` 的方言改写等默认禁用;主键用 `GENERATED ALWAYS AS IDENTITY` + `useGeneratedKeys` 回填,UPSERT 语义应用层"先查后写 + 唯一约束兜底"。
4. 【PG-强制】JPA(Hibernate)交付物:禁止 `nativeQuery` 中出现方言 SQL(三-10 红线清单);`@GeneratedValue` 统一 `IDENTITY` 策略(勿用 `SEQUENCE`/`TABLE`);实体上 **禁止 `@Where`、`@Formula`、数据库端 `@OnDelete` 等引擎耦合注解**;`hibernate.jdbc.batch_size` 必须开启(≥ 50),且批处理会话内禁止逐条 `persist` + 即时 flush。
5. 【PG-强制】事务注解边界最小化:`@Transactional` 只包数据库操作,标注类(整个 Service 类)默认禁止,只标注具体方法;事务方法内禁止 RestTemplate/Feign/HTTP 调用(三-20);超时必配(`@Transactional(timeout=...)`)。
6. 【PG-推荐】MyBatis `fetchSize` 对大结果集必须显式设置(流式读取),避免一次性拉全表进内存(日结、对账任务尤其注意)。
7. 【PG-推荐】`selectList` 返回的实体与 DTO 显式映射(MapStruct 等),禁止 `List<Map<String,Object>>` 直接对外(通用条款 ④)。

### 4.3 Go(pgx / sqlx / GORM)

1. 【PG-强制】驱动统一 `pgx`(v5,含连接池 `pgxpool`),禁止混用 `database/sql` + `lib/pq` 的旧栈;`pgxpool` 的 `MaxConns`、`MaxConnLifetime`、`MaxConnIdleTime` 按《PG 标准白皮书》配置,`MaxConnLifetime` 必须小于 PG/中间件空闲超时。
2. 【PG-强制】**禁用 pgx 方言 API**:`pgx.Batch` 之外的 `CopyFrom` 仅限 DBA 审批的批量任务使用;查询中的 `$1` 占位符虽是 pgx 原生格式,经 sqlx/GORM 时统一走各自参数绑定,禁止 `fmt.Sprintf` 拼 SQL(注入点)。
3. 【PG-强制】GORM 交付物:**禁用 `clause.OnConflict`、`clause.Returning`**;`AutoMigrate` 禁止在生产环境执行(DDL 走变更流程,通用标准 5.4);`Save()` 全字段覆盖禁止(通用条款 ⑤),更新统一 `Updates(map)`/`UpdateColumn` 指定字段;`RowsAffected` 必须检查(防超卖条三-18 的判定依据)。
4. 【PG-强制】事务用 `db.Transaction(func(tx) error)` 封装,闭包内禁止 HTTP 调用(三-20);禁止手工 `Begin()` 后跨函数传递 `tx` 导致事务悬挂(防长事务,三-12);全局统一注册事务超时与 `statement_timeout`。
5. 【PG-推荐】批量插入统一 `pgx.Batch` / GORM `CreateInBatches`(批 ≥ 100),禁止循环单条 `INSERT`;日结类大批量走 COPY 工具库,项目间复用。
6. 【PG-推荐】`sqlx` 的 `StructScan` 显式字段映射,禁止 `MapScan` 裸 map 对外(通用条款 ④);context 超时必须从请求层贯穿到每一查询(`QueryRowContext` 等),禁止无 ctx 的裸调用。

### 4.4 跨栈一致性要求

1. 【餐饮-强制】同一系统的 Python/Java/Go 服务若访问同一 PG 实例,模型定义(表结构、字段命名、状态枚举值)以《通用数据库标准》第 3 节命名与本文建表规约为唯一事实,各栈模型代码同构;禁止某栈私有建表或私有字段命名。
2. 【餐饮-强制】连接池总容量=所有服务池上限之和,登记 CMDB 并纳入 DBA 容量评估,新增服务上线前必须申请配额,禁止各自随意调大 MaxConn(参考《PG 标准白皮书》连接数参数)。
3. 【餐饮-推荐】各栈统一走配置中心管理连接串与池参数,禁止散落各处;慢 SQL 日志、statement_timeout 阈值全栈一致(便于跨栈排查高峰问题)。

---

## 五、附则

- 本规约承接《通用数据库标准》V1.1:凡涉可移植性(主键、类型、方言 SQL、存储过程/触发器、PG 插件与索引特性)以《通用数据库标准》0.1/1.6 为准,本规约只做 PG 侧细化;80/20 法则下 PG 特有能力(分区、jsonb、GIN/BRIN、pg_trgm 等)均为"评审后的例外",不是默认选项。
- 与《MySQL 数据库开发规约(餐饮版)》为姊妹篇:通用条款两库一致,差异条款均已注明引擎原因;团队与供应商在两库间迁移时,按本文附带的差异点对照即可。
- 引擎专属参数、备份、监控阈值以《PG 标准白皮书》与《PG 初始化参数清单》为准;本规约只管"开发怎么写"。
- 供应商交付的表设计与 SQL 按本规约 + 《通用数据库标准》7.1 Checklist 验收,可移植性检查不通过即限期整改。
- 修订:每半年评审;PG 大版本升级或白皮书修订时同步更新。

---

## 附:MySQL 版 → PG 版 快速对照表

| 场景 | MySQL 写法 | PG 写法 | 备注 |
| --- | --- | --- | --- |
| 无符号约束 | `unsigned` | `CHECK (col >= 0)` | PG 无 unsigned |
| 布尔 | `tinyint(1)` 0/1 | 原生 `boolean` | 类型互译无损 |
| 金额 | `DECIMAL(12,2)` | `numeric(12,2)` | decimal 为 numeric 别名 |
| 长文本拆表 | text 拆独立表 | 同表 `text` 即可 | TOAST 行外存储 |
| 判空函数 | `ISNULL(x)` | `x IS NULL` | 标准语法 |
| 空值兜底 | `IFNULL()`/`IF()` | `COALESCE()` | 标准函数 |
| 自增主键 | `AUTO_INCREMENT` | `GENERATED ALWAYS AS IDENTITY` | 勿用 serial |
| 字符集 | utf8mb4 | UTF8 | 语义等价 |
| UPSERT | `ON DUPLICATE KEY UPDATE` | 禁用(`ON CONFLICT` 同禁) | 先查后写+唯一约束 |
| 取回主键 | `LAST_INSERT_ID()` | ORM flush 回填 / 禁 `RETURNING` | 标准能力 |
| 标识符引号 | 反引号 | 一律小写不带引号 | PG 引号标识符是坑 |
| 大小写比较 | 默认不敏感 | 默认敏感,应用层归一 | 两库行为不同 |
| 在线加索引 | 默认在线 | 必须 `CONCURRENTLY` | PG 不加会锁写 |
| 批量写入 | 多值 VALUES | COPY / executemany 批量 | PG 逐行写代价高 |
| 连接模型 | 连接轻量,连接池建议 | 连接重,连接池强制 | 后端进程模型 |
