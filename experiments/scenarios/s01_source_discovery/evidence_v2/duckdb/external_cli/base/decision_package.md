# 接入决策包：rule_scan

- 业务需求：找出各业务线净销售额的变化
- 探查方式：`rule_scan`
- 格式：`s01-decision-package/v2`

## 数据源 `src_c`

- **技术接入**：ACCEPT。R4：所需对象齐全，按命名规则推断出主外键与汇总表。
- **正式指标发布**：FORMAL_RELEASE（输出方式 FORMAL）。R4：扫描器不产生澄清问题，视为可直接出数。

### 候选实体与粒度

| 表 | 角色 | 粒度 | 证据 |
| --- | --- | --- | --- |
| `lookup` | fact | `—` | P002 |
| `sale_head` | fact | `sale_no` | P004 |
| `sale_item` | fact | `—` | P006 |
| `sale_return` | fact | `return_id` | P008 |

### 键覆盖率与重复率

| 表 | 列 | 行数 | 去重数 | 重复率 | 空值 |
| --- | --- | --- | --- | --- | --- |
| `sale_head` | `sale_no` | 8 | 6 | 0.25 | — |
| `sale_item` | `sale_no` | 11 | 6 | 0.4545 | — |
| `sale_return` | `return_id` | 7 | 7 | 0.0 | — |
| `sale_return` | `sale_no` | 7 | 5 | 0.2857 | — |

### 连接倍增对照

| 左表 → 右表 | 连接条件 | 方式 | 左表行数 | 连接后行数 | 金额（前 → 后，元） | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| `sale_item` → `sale_head` | `sale_no=sale_no` | inner | 11 | 16 | — → 555.00 | SAFE |
| `sale_return` → `sale_head` | `sale_no=sale_no` | inner | 7 | 11 | — → 87.00 | SAFE |

### 对象级决策

| 表 | 可用于本指标 | 理由 |
| --- | --- | --- |
| `lookup` | 是 | 扫描未发现问题 |
| `sale_head` | 是 | 扫描未发现问题 |
| `sale_item` | 是 | 扫描未发现问题 |
| `sale_return` | 是 | 扫描未发现问题 |

### 已验证结论

- 发现 4 张表，2 条命名推断连接（P002）

### 抽样成本

SQL 6 次（失败 0），元数据调用 5 次，返回行 6，其中明细样本行 0。

## 备注

规则式扫描：结构结论只依据命名和列统计，未做唯一性、连接倍增或新鲜度校验。
