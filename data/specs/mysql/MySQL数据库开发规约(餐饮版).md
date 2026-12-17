# MySQL 数据库开发规约(餐饮版)

> 层级:**MySQL 引擎专属开发规约**(承接《通用数据库标准》V1.1 第 0.1/1.6 节)
> 来源:《阿里巴巴 Java 开发手册》MySQL 数据库章节(developer.aliyun.com/article/1589859)摘录 + 餐饮龙头业务特性补充
> 文档版本:V1.1(4 章扩为 Python/Java/Go 三栈数据访问层规约)
> 维护方:Infra / DBA 团队
> 生效日期:2026-12-10
> 适用范围:所有使用 MySQL 8.0 的项目与供应商交付物,覆盖 Python / Java / Go 三栈数据访问层

**条款分级与来源标记**:
- 【强制】/【推荐】/【参考】:沿用阿里手册原始分级,条款内容为原文摘录或忠实转写;
- 【餐饮-强制】/【餐饮-推荐】:基于连锁餐饮业务特性(门店、POS、点单支付、外卖对接、午晚市高峰)新增,公司自定义条款;
- 与《通用数据库标准》冲突处,以《通用数据库标准》V1.1 为准(如主键方案、分库分表阈值)。

---

## 一、建表规约

### 1.1 原文摘录(阿里手册)

1. 【强制】表达是与否概念的字段,必须使用 `is_xxx` 方式命名,数据类型是 `unsigned tinyint`(1 表示是,0 表示否)。
   说明:任何字段如果为非负数,必须加 unsigned。
   正例:逻辑删除字段名 `is_deleted`,1 表示删除,0 表示未删除。
2. 【强制】表名、字段名必须使用小写字母或数字,**禁止数字开头,禁止两个下划线中间只出现数字**。数据库字段名的修改代价很大,无法预发布,字段名需慎重考虑。
   说明:MySQL 在 Windows 下不区分大小写,但 Linux 下默认区分,库名、表名、字段名均不允许出现大写字母。
   正例:`aliyun_admin`,`rdc_config`,`level3_name`
   反例:`AliyunAdmin`,`rdcConfig`,`level_3_name`
3. 【强制】表名不使用复数名词(与《通用数据库标准》3.2 中 MongoDB 集合名规则不同,MySQL 侧以本规约为准)。
4. 【强制】禁用保留字,如 `desc`、`range`、`match`、`delayed` 等,参考 MySQL 官方保留字列表。
5. 【强制】索引命名:主键 `pk_字段名`;唯一索引 `uk_字段名`;普通索引 `idx_字段名`。
6. 【强制】小数类型用 `decimal`,禁止 `float` / `double`。超出 decimal 范围时,将数据拆成整数和小数分开存储。
7. 【强制】存储的字符串长度几乎相等时,使用 `char` 定长类型。
8. 【强制】`varchar` 长度不超过 5000;大于此值定义 `text`,**独立成表,用主键对应**,避免影响其它字段索引效率。
9. 【强制】表必备三字段:`id`, `gmt_create`, `gmt_modified`。
   说明:id 必为主键,`unsigned bigint`,单表自增、步长 1;两时间字段均为 datetime。
   > 与公司标准的适配:公司统一代理键方案见《通用数据库标准》1.6.1;时间字段命名采用 `gmt_create / gmt_modified`,应用层负责赋值。
10. 【推荐】表名加上"业务名称_表的作用",如 `alipay_task` / `trade_config`。
11. 【推荐】库名与应用名称尽量一致。
12. 【推荐】修改字段含义或对字段表示的状态追加时,及时更新字段注释。
13. 【推荐】字段允许适当冗余以提高查询性能,但冗余字段必须:(1)不是频繁修改的字段;(2)不是 varchar 超长字段,更不能是 text 字段。
    正例:商品类目名称使用频率高、长度短、基本不变,可在关联表冗余存储,避免 join。
14. 【推荐】单表行数超过 500 万行或单表容量超过 2GB,才推荐分库分表;预计三年后达不到该级别的,不要建表时就分库分表。
15. 【参考】选择合适的存储长度,节约表空间与索引存储,提升检索速度:150 岁以内 `unsigned tinyint`;数万 `unsigned smallint`;数千万 `unsigned int`;超大 `unsigned bigint`。

### 1.2 餐饮业务补充

16. 【餐饮-强制】**金额字段统一规范**:订单金额、优惠金额、支付金额、储值余额等,统一命名后缀 `_amt`,类型 `DECIMAL(12,2)`,禁止 float/double,禁止用"分"为单位的整数存金额(避免多团队换算口径不一)。
    说明:优惠分摊产生的尾差(如 3 人分摊 10 元),在应用层做尾差归集(通常归到主单/最后一行),禁止依赖数据库计算。
17. 【餐饮-强制】**营业日字段**:涉及营业归属的表(订单、流水、交接班、库存),必须冗余 `business_date DATE` 字段,由应用层按"营业日规则"(跨零点计入前一营业日,具体切点由营业日配置中心统一下发)赋值;报表统计以 `business_date` 为准,禁止用 `gmt_create` 聚合营业数据。
    说明:餐饮门店普遍存在跨零点经营,直接按自然日统计会导致晚市订单归属错误。
18. 【餐饮-强制】**门店维度字段**:门店维度的业务表(订单、库存、排班、会员消费)必须包含 `shop_id`(unsigned bigint)并作为联合索引首列;单店查询禁止出现跨店全表扫描。
19. 【餐饮-强制】**对外订单号不依赖数据库自增**:对外暴露的单号(POS 小票号、外卖单号)由应用层发号器(雪花 ID 或规则号)生成,自增 id 仅作内部主键,防止遍历和数据量泄露。
20. 【餐饮-强制】**平台对接单号唯一**:对接外卖/第三方平台(美团、饿了么等)的表,平台单号必须建唯一索引(`uk_platform_order_no`),作为幂等边界,防止回调重推产生重复订单。
21. 【餐饮-强制】**手机号等敏感字段加密存储**,另建 `mobile_cipher_hash`(前缀 hash)字段建索引用于查询;禁止明文手机号建索引。
22. 【餐饮-推荐】状态类字段(订单状态、支付状态)用 `tinyint unsigned` + 应用层枚举,注释中写明取值含义;状态流转必须由应用层状态机控制。
23. 【餐饮-推荐】高增长流水表(订单流水、支付流水、操作日志)建表时即规划 `business_date` 归档策略,归档作业由 DBA 统一执行,不在业务库内做长周期保留。

---

## 二、索引规约

### 2.1 原文摘录(阿里手册)

1. 【强制】业务上具有唯一特性的字段,即使是多个字段的组合,也必须建成唯一索引。即使应用层做了完善校验,只要没有唯一索引,必然有脏数据产生(墨菲定律)。
2. 【强制】**超过三个表禁止 join**。join 字段数据类型必须绝对一致;关联字段必须有索引。
3. 【强制】在 varchar 字段上建立索引时,必须指定索引长度,不必对全字段建索引;区分度可用 `count(distinct left(列名, 索引长度))/count(*)` 确定,一般长度 20 区分度可达 90% 以上。
4. 【强制】页面搜索严禁左模糊或全模糊,需要全文检索请走搜索引擎(公司对应 ES,见《ES 标准白皮书》)。
5. 【推荐】利用索引有序性处理 `order by`:order by 最后的字段是组合索引的一部分并放在索引组合顺序最后,避免 filesort。
   正例:`where a=? and b=? order by c`,索引 `a_b_c`。
   反例:索引中有范围查找时有序性无法利用,如 `WHERE a>10 ORDER BY b`。
6. 【推荐】利用覆盖索引避免回表(explain 的 extra 出现 `using index`)。
7. 【推荐】超多分页场景利用延迟关联或子查询优化:MySQL 是取 offset+N 行再丢弃前 offset 行,offset 特别大时效率低下;控制返回总页数,或先定位 id 段再关联。
   正例:`SELECT a.* FROM 表1 a, (SELECT id FROM 表1 WHERE 条件 LIMIT 100000,20) b WHERE a.id=b.id;`
8. 【推荐】SQL 性能目标:至少 range 级别,要求 ref 级别,最好是 consts(主键或唯一索引单行匹配)。`type=index`(索引全扫描)比 range 更差。
9. 【推荐】组合索引区分度最高的放最左;非等号与等号混合时,等号条件的列前置,如 `where a>? and b=?` 索引应为 `b_a`。
10. 【推荐】防止字段类型不同造成的隐式转换导致索引失效(如字符串列传数字)。
11. 【参考】建索引避免两个极端:认为一个查询就要一个索引(宁滥勿缺);认为索引拖慢写入就一概不建(宁缺勿滥);抵制唯一索引、把业务唯一性都放应用层"先查后插"。

### 2.2 餐饮业务补充

12. 【餐饮-强制】**门店维表查询的索引模板**:高频单店查询统一以 `shop_id` 为首列建联合索引(如 `idx_shop_business_date(shop_id, business_date)`),覆盖"某店某日"的高频查询。
13. 【餐饮-推荐】**午晚市高峰前置检查**:上线前对新 SQL 用 explain 评审,高峰核心链路(下单、支付、取餐核销)SQL 禁止全表扫描与 filesort。

---

## 三、SQL 语句规约

### 3.1 原文摘录(阿里手册)

1. 【强制】不要用 `count(列名)` 或 `count(常量)` 替代 `count(*)`。`count(*)` 是 SQL92 标准语法,与 NULL 无关;`count(列名)` 不统计该列为 NULL 的行。
2. 【强制】`count(distinct col)` 计算除 NULL 外的不重复行数;`count(distinct col1, col2)` 中若一列全为 NULL,即使另一列有值也返回 0。
3. 【强制】当某列值全为 NULL 时,`count(col)` 返回 0 但 `sum(col)` 返回 NULL,注意 NPE/空值问题。
   正例:`SELECT IF(ISNULL(SUM(g)), 0, SUM(g)) FROM table;`
4. 【强制】使用 `ISNULL()` 判断 NULL 值。NULL 与任何值直接比较都为 NULL,`NULL<>NULL`、`NULL=NULL`、`NULL<>1` 均非 true/false。
5. 【强制】分页查询前 count 为 0 应直接返回,避免执行后续分页语句。
6. 【强制】**不得使用外键与级联**,一切外键概念在应用层解决。外键与级联只适合单机低并发,级联更新强阻塞,有更新风暴风险,且影响插入速度。
7. 【强制】**禁止使用存储过程**,难调试、难扩展、没有移植性。(公司标准加码:触发器、函数、事件一并禁止,见《通用数据库标准》1.6.8。)
8. 【强制】数据订正的删除和修改,必须先 select 确认无误再执行;生产订正走 DBA 变更流程。
9. 【推荐】`in` 操作能避免则避免,不可避免时集合元素数量控制在 1000 个之内。
10. 【参考】字符存储统一 utf-8;需存储 emoji 时用 utf8mb4(公司标准:MySQL 一律 utf8mb4,见《通用数据库标准》1.6.9)。
11. 【参考】`TRUNCATE TABLE` 比 DELETE 快,但无事务、不触发 trigger、可能造成事故,不建议在开发代码中使用。

### 3.2 餐饮业务补充

12. 【餐饮-强制】**高峰期禁令**:每日 11:00-13:30、17:00-20:30(以门店实际高峰配置为准)禁止执行批量订正、大事务、报表类全表扫描 SQL;批量任务(日结、对账、积分汇总)安排在闭店后窗口(按 business_date 触发),由调度平台统一下发,禁止应用自起定时任务直连生产库。
13. 【餐饮-强制】**库存/次数扣减防超卖**:库存扣减、次卡次数扣减必须用条件更新(`UPDATE ... SET stock = stock - N WHERE id=? AND stock >= N`)或乐观锁 version 字段,并检查 affected rows;禁止"先查后改"裸写。售卖完毕场景不允许出现负库存。
14. 【餐饮-强制】**状态推进乐观并发**:订单状态推进必须带前置状态条件(`UPDATE ... SET status=新 WHERE id=? AND status=旧`),防止并发场景下状态被覆盖(如退单与出餐并发)。
15. 【餐饮-强制】**事务边界短小**:点单-支付核心事务内禁止调用外部 HTTP(外卖平台接口、支付渠道、短信),外部调用一律移出事务,采用"本地状态表 + 重试/补偿"模式。
16. 【餐饮-推荐】幂等设计:支付回调、退款、优惠券核销等入口,以唯一索引(交易号/核销码)为幂等边界,重复请求返回原结果而非报错。
17. 【餐饮-推荐】总部侧跨店统计(经营日报、菜品销量排行)禁止直连在线业务库聚合,一律走报表库/BI 链路(公司对应 Doris,见《Doris 标准白皮书》)。

---

## 四、ORM 与数据访问层规约(Python / Java / Go)

> 阿里原文此章基于 Java MyBatis/iBATIS,现按公司技术栈与供应商常见交付栈分三小节。三栈共用的通用条款为:
> **① 显式字段列表禁止 `SELECT *`;② 一律绑定参数防注入,禁止字符串拼接 SQL;③ 更新必须同步维护 `gmt_modified`;④ 查询结果映射到明确的模型/DTO,禁止裸 Map/dict 对外暴露;⑤ 禁止"大而全"全字段覆盖更新,只更新有改动的字段;⑥ 控制事务范围,事务内禁外部调用(见三-15);⑦ 统一分页封装(count=0 直接返回,见三-5),项目内复用不重复造轮子。**
> 以下各栈条款是在通用条款之上的 MySQL 特化与加码。

### 4.1 Python(SQLAlchemy)

1. 【强制】查询显式指定字段列表:使用 `query(Model.col1, Model.col2)` 或 `with_entities(...)`,禁止整实体查询返回不需要的大字段。
2. 【强制】**参数绑定防注入**:一律使用绑定参数(`session.execute(text("... WHERE id=:id"), {"id": x})` 或 ORM 表达式),禁止 f-string/format/% 拼接 SQL 片段(对应原文 `#{}` 与 `${}` 之别)。
3. 【强制】**ORM 层禁用 MySQL 方言 API**:`insert().on_duplicate_key_update()`、`insert().prefix_with()` 方言技巧等默认禁用;UPSERT 语义用"先查后写 + 唯一约束兜底"(《通用数据库标准》1.6.6);自增 id 靠 `AUTO_INCREMENT` 主键,ORM flush 后自动回填。
4. 【强制】连接字符集显式配置 utf8mb4(连接串/创建引擎参数),禁止依赖服务器默认值,防止 emoji 与中文乱码。
5. 【餐饮-强制】布尔属性与 `is_xxx` 字段映射:模型属性名不加 `is` 前缀(如 `deleted`),通过显式 `mapped_column("is_deleted")` 映射,避免序列化框架误解析(与原文条款语义一致)。
6. 【推荐】批量写入统一 `session.execute(insert(Model), list_of_dicts)` 批量语法,禁止循环 `session.add()` 逐行 flush;大批量任务走 DBA 提供的批量工具。
7. 【推荐】session 生命周期绑定请求/事务边界,禁止跨请求持有 session(防长事务与连接泄漏);引擎统一配置语句超时。

### 4.2 Java(MyBatis / MyBatis-Plus / JPA)

> 阿里手册 ORM 章原文即以 MyBatis 为背景:显式字段列、`#{}` 绑定、resultMap 显式映射、禁止 queryForList 全量拉取等条款在 Java 栈直接适用,此处只列 MySQL 特化。

1. 【强制】驱动统一 MySQL Connector/J,**连接池统一 HikariCP**,`maxLifetime` 必须小于 MySQL `wait_timeout`(防止借出已被服务端断开的死连接,这是 MySQL + 连接池最经典的事故);禁止每次请求新建 Connection。
2. 【强制】`#{}` 走 PreparedStatement 绑定,`${}` 是文本替换即注入点,除 `ORDER BY` 列名等白名单场景(需评审+校验器)外一律禁止(原文红线)。
3. 【强制】JDBC 批量必须开启 `rewriteBatchedStatements=true`(否则 JDBC batch 仍是逐条发送);Hibernate 交付物必须配置 `hibernate.jdbc.batch_size >= 50`。
4. 【强制】JPA(Hibernate)交付物:`@GeneratedValue` 统一 `IDENTITY` 策略(禁 `SEQUENCE`/`TABLE`);注意 IDENTITY 策略下 Hibernate 会关闭 JDBC batch,高频写入表主键建议改用应用层雪花 ID(《通用数据库标准》1.6.1);禁止 `nativeQuery` 中出现 MySQL 方言(`REPLACE INTO`、`ON DUPLICATE KEY UPDATE`、`LAST_INSERT_ID()` 拼接等,通用标准 1.6.6 红线)。
5. 【强制】MyBatis-Plus `saveOrUpdate` 默认"先查后写"**非原子**,禁止直接依赖:并发入口必须唯一索引兜底并捕获重复键异常按幂等处理(三-16);其 `insertBatch` 底层若逐条执行需评估改写。
6. 【强制】事务注解边界最小化:`@Transactional` 只标注具体方法,禁止标注整个 Service 类;事务方法内禁止 RestTemplate/Feign/HTTP 调用(三-15);必配 `timeout` 与 `rollbackFor`。
7. 【推荐】大结果集(MySQL 流式)必须设置 `fetchSize=Integer.MIN_VALUE`(流式)或 `useCursorFetch=true`,避免日结/对账任务一次性拉全表进内存。
8. 【推荐】查询结果用实体/DTO 显式映射(MapStruct 等),禁止 `List<Map<String,Object>>` 直接对外(通用条款 ④)。

### 4.3 Go(GORM / sqlx / database/sql)

1. 【强制】驱动统一 `go-sql-driver/mysql`(GORM 用其官方 dialect 封装),DSN 必须显式 `charset=utf8mb4&parseTime=true&loc=Local`(时间解析与字符集是 Go + MySQL 的两大坑);`SetMaxOpenConns`/`SetMaxIdleConns`/`SetConnMaxLifetime` 按《MySQL 标准白皮书》配置,`ConnMaxLifetime` 必须小于 `wait_timeout`。
2. 【强制】**禁用 GORM `clause.OnConflict`(MySQL 底层即 `ON DUPLICATE KEY UPDATE`,方言红线)**;`AutoMigrate` 禁止在生产环境执行(DDL 走变更流程,通用标准 5.4);`Save()` 全字段覆盖禁止(通用条款 ⑤),更新统一 `Updates(map)`/`UpdateColumn` 指定字段。
3. 【强制】**`RowsAffected` 必须检查**:条件更新(防超卖三-13、状态推进三-14)以 affected rows 判定成败,禁止执行后不判断。
4. 【强制】事务用 `db.Transaction(func(tx) error)` 闭包封装,闭包内禁止 HTTP 调用(三-15);禁止手工 `Begin()` 后跨函数传递 `tx` 导致事务悬挂与连接占用。
5. 【强制】查询统一参数绑定,禁止 `fmt.Sprintf` 拼 SQL(注入点);`ORDER BY` 动态列名必须经白名单校验。
6. 【推荐】批量插入统一 GORM `CreateInBatches`(批 >= 100)或多值 VALUES 拼接绑定,禁止循环单条 `INSERT`;`sqlx` 用 `StructScan` 显式映射,禁止 `MapScan` 裸 map 对外。
7. 【推荐】context 超时从请求层贯穿到每一查询(`QueryRowContext` 等),禁止无 ctx 的裸调用;高峰核心链路设置语句级超时。

### 4.4 跨栈一致性要求

1. 【餐饮-强制】同一系统的 Python/Java/Go 服务若访问同一 MySQL 实例,模型定义(表结构、字段命名、状态枚举值)以《通用数据库标准》第 3 节命名与本文建表规约为唯一事实,各栈模型代码同构;禁止某栈私有建表或私有字段命名。
2. 【餐饮-强制】连接池总容量=所有服务池上限之和,登记 CMDB 并纳入 DBA 容量评估(对照实例 `max_connections`),新增服务上线前必须申请配额,禁止各自随意调大 MaxOpenConns。
3. 【餐饮-推荐】各栈统一走配置中心管理连接串与池参数,禁止散落各处;慢 SQL 日志阈值、`long_query_time`、语句超时全栈一致(便于跨栈排查午晚市高峰问题)。

---

## 五、附则

- 本规约承接《通用数据库标准》V1.1:凡涉可移植性(主键、类型、方言 SQL、存储过程等)以《通用数据库标准》0.1/1.6 为准,本规约只做 MySQL 侧细化。
- 原文摘录条款以《阿里巴巴 Java 开发手册》为准,餐饮补充条款由架构组维护;冲突时以《通用数据库标准》收口。
- 供应商交付的 SQL 与表设计按本规约验收(检查点见《通用数据库标准》7.1 Checklist)。
- 修订:每半年评审;MySQL 白皮书《MySQL 标准白皮书》第 5 节与本规约不一致处,以较严者为准并同步修订。
