# TaoTell

Bittensor 上的预测子网：矿工提交预测，验证者按延迟的真实结果打分，权重和 emission 奖励校准好的矿工；网页是子网的窗口。

## 状态

P1 · NetUID 验证进行中（2026-12-06 提前启动）

## 这是什么

- 一个 Track 1 子网：forecast 是数字商品，miner/validator/weights/emission 是主体。
- 一个公开看板和 API：让人看见问题、共识概率、结算结果和战绩。
- 矿工入口是 CLI/程序；网页 v1 只读，不连钱包、不签名、不提交。
- 一个可复算的证据系统：每道题、每次提交、每个分数都有记录和哈希。

## 不是什么

- 不是下注平台，不碰用户资金，不做结果代币。
- 不自建钱包、质押或交易；这些接 Bittensor 官方原语。
- 不是行情看板，不是聊天应用，不是 TUI。

## 目录

```text
docs/            产品、计划、集群、接口、题目、演示脚本
src/taotell/
  subnet/        miner、validator、protocol、链上读写
  mechanism/     题目、commit-reveal、Brier、结算、记录
  api/           只读 API
web/             看板
wireframes/      线框
tests/           测试
scripts/         开发与运维脚本
deploy/          部署
data/            题目、快照、提交、结算、分数
reviews/         独立复审报告
```

## 文档

- [产品定义](docs/product.md)
- [执行规划](docs/plan.md)
- [开发集群](docs/cluster.md)
- [接口契约](docs/interfaces.md)
- [首批题目](docs/questions.md)
- [演示脚本](docs/demo-script.md)
- [决策记录](docs/decisions.md)

## 开发

P0 只有文档和目录骨架。代码、依赖和命令在 P0 冻结后由 core / mechanism / product 三条线建立；在那之前不写占位命令。
