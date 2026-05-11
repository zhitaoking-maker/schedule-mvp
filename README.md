# 学生会排班空闲热力表

一个用于学生会快速排班的极简 MVP：上传多份固定格式课表 PDF，提取每个人周一至周五第 1-12 节的空闲时间，生成可视化热力表，并支持导出 Excel。

## 当前能力

- 多 PDF 上传与汇总。
- 自动从 PDF 标题中提取姓名，文件名仅作为兜底。
- 使用 `pdfplumber.extract_tables()` 读取课表网格。
- 周一至周五、第 1-12 节二维矩阵聚合。
- 页面热力表展示：空闲人数越多，颜色越深。
- Excel 导出：包含空闲人数、名单和热力图配色。

## 技术栈

- 前端：原生 HTML、CSS、JavaScript。
- 后端：Python、FastAPI、pdfplumber、openpyxl。
- 本地兜底服务：Python `http.server`。
- 部署：Netlify 静态站点。

## 项目结构

```text
schedule-mvp/
  backend/
    main.py              # FastAPI API
    parser.py            # PDF 解析、空闲矩阵聚合、Excel 导出
    simple_server.py     # 本地零框架 HTTP 服务
    requirements.txt
  frontend/
    index.html           # 上传、热力表、Excel 下载 UI
  netlify.toml           # Netlify 静态部署配置
```

## 本地运行

安装依赖：

```powershell
cd D:\codex\schedule-mvp\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

启动 FastAPI：

```powershell
uvicorn main:app --reload
```

如果只想快速本地跑通，也可以启动兜底服务：

```powershell
python simple_server.py
```

浏览器打开：

```text
http://127.0.0.1:8000
```

## Netlify 部署说明

当前 Netlify 部署的是 `frontend/` 静态页面。

重要限制：PDF 解析和 Excel 导出依赖 Python 后端，Netlify 原生 Functions 默认是 Node 运行时，因此线上静态页面不会自动拥有完整解析能力。完整功能请使用本地 Python 后端，或在后续版本中把解析服务迁移到独立 Python API 服务。

## 解析规则

- 只处理学校导出的标准网格课表 PDF。
- 表格列识别为周一至周五。
- 表格行识别为第 1-12 节。
- 单元格为 `""` 时判定为空闲。
- 单元格为 `None` 时视为合并课程格的延续，不判定为空闲。

## 待完善功能

- 添加数据库：保存成员、上传记录、历史汇总结果和常用排班方案。
- 自动排班功能：根据活动时间、人手需求、成员空闲矩阵自动推荐排班。
- 线上后端部署：将 Python 解析 API 部署到支持 Python 的云服务，并让 Netlify 前端调用线上 API。
- 成员去重与姓名确认：处理同名、文件名错误、PDF 标题缺失等情况。
- Excel 格式增强：增加冻结窗格、筛选、最佳时间段高亮和导出文件命名规则。

## 开发备注

第一版目标是跑通学生会排班闭环，不做登录、权限、复杂异常处理和多学校格式兼容。
