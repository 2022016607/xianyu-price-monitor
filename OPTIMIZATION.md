# 优化方向 · GitHub 高星参考

整理自 2026-12 检索的高星开源仓库。星数为近似值，会随时间变化。

## 1. 闲鱼爬虫 / 价格监控模式（最高优先）

- **Usagi-org/ai-goofish-monitor** ★~21.6k — https://github.com/Usagi-org/ai-goofish-monitor
  Playwright + AI 的闲鱼多任务实时监控。建议：把当前 `scrape_v4.py` 升级为 **Playwright 持久化会话 + 任务队列**，支持多关键词并发与断点续跑。
- **dgtlmoon/changedetection.io** ★~36k — https://github.com/dgtlmoon/changedetection.io
  价格 / 网页变更检测，90+ 通知渠道（含 Apprise）。建议：用其**阈值告警 + 多渠道通知**替换手写提醒逻辑，接入邮件 / Telegram / Server酱。
- **jistudio/goofish-xianyu-scraper** — 闲鱼搜索 / 卖家 / 评论抓取（上传前建议直接访问其 GitHub 页核实）。
  建议：对照其解析字段与去重入库逻辑，补强 `api_search_200.json` 等本地样例。

## 2. 全栈模板对齐

- **fastapi/full-stack-fastapi-template** ★~42k — https://github.com/fastapi/full-stack-fastapi-template
  官方全栈模板。建议：对齐目录结构、鉴权（JWT 已有 python-jose）、Docker 与 CI，把 `backend_dev_report.md` / `frontend_dev_report.md` 里的约定沉淀进仓库规范。

## 3. CI / 工程化

- **BrianPugh/python-template** — https://github.com/BrianPugh/python-template
  建议：后端套用其 pre-commit（ruff/black）、单测、coverage、release workflow。
- **GitHub Actions matrix**（setup-python + setup-node 缓存、`paths` 过滤）
  建议：当前 `.github/workflows/ci.yml` 已分 backend / frontend 两 job；可加 `paths-ignore`（改 README 不触发重 CI），并对 monorepo 做按路径触发。
- 前端 `npm run build` 含 `tsc -b` 类型检查；CI 暂用 `vite build` 保证绿，建议本地先跑通 `npx tsc --noEmit` 再启用类型门禁。

## 4. 数据与隐私

- 已排除 `.env`、`.xianyu_cookies.json`（含 cookie）——上传前再次确认无密钥残留。
- `campus_trade.db` 未入库，用 `init_db_sqlite.py` 重建；建议在 README 补一句初始化说明。
