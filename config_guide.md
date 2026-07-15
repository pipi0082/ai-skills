# 配置参考指南

本文档详细说明 `cross_system_transfer.py` 脚本的配置方式、选择器获取方法和常见问题排查。

---

## 1. 环境准备

### 1.1 安装依赖

```bash
# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate   # Linux/macOS
# venv\Scripts\activate    # Windows

# 安装 Playwright
pip install playwright

# 安装浏览器内核
python -m playwright install chromium
```

### 1.2 运行脚本

```bash
# 基本运行
python cross_system_transfer.py --config config.json

# 从第 5 行开始（断点续传，0-based 索引）
python cross_system_transfer.py --config config.json --start-row 4

# 试运行（只从 A 读取，不写入 B）
python cross_system_transfer.py --config config.json --dry-run

# 详细日志
python cross_system_transfer.py --config config.json --verbose
```

---

## 2. 配置文件详解

配置文件为 JSON 格式，由以下部分组成：

### 2.1 全局配置

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `headless` | bool | `false` | 是否无头模式运行（调试时设为 `false` 可看到浏览器操作） |
| `slow_mo_ms` | int | `100` | 每个操作之间的延迟（毫秒），方便观察 |
| `delay_between_rows_ms` | int | `500` | 每行处理之间的延迟（毫秒） |
| `retry_count` | int | `2` | 粘贴操作失败时的重试次数 |
| `screenshot_on_error` | bool | `true` | 出错时自动截图保存到 output 目录 |
| `output_dir` | string | `"./output"` | 输出目录（截图、汇总报告） |
| `log_file` | string | `"transfer.log"` | 日志文件路径 |
| `total_rows` | int | **必填** | 要处理的总行数 |

### 2.2 System A 配置（数据源 - 复制方）

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `url` | string | **必填** | A系统页面URL |
| `cookies` | string/list | `[]` | Cookie，支持字符串格式或对象数组 |
| `row_selector` | string | **必填** | 表格行的 CSS 选择器 |
| `cell_selector` | string | **必填** | 行内要复制的单元格的 CSS 选择器 |
| `wait_selector` | string | `null` | 页面加载后等待出现的元素选择器 |
| `wait_timeout_ms` | int | `30000` | 等待超时时间（毫秒） |
| `click_row_before_copy` | bool | `false` | 复制前是否需要点击行（某些系统需点击才能加载数据） |
| `click_wait_ms` | int | `500` | 点击行后等待时间（毫秒） |
| `extra_wait_ms` | int | `0` | 额外等待时间（毫秒） |
| `viewport` | object | `null` | 浏览器视口大小 `{width, height}` |

### 2.3 System B 配置（目标系统 - 粘贴方）

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `url` | string | **必填** | B系统页面URL |
| `cookies` | string/list | `[]` | Cookie，格式同 A |
| `row_selector` | string | **必填** | 表格行的 CSS 选择器 |
| `input_selector` | string | **必填** | 行内目标输入框的 CSS 选择器 |
| `wait_selector` | string | `null` | 页面加载后等待出现的元素选择器 |
| `wait_timeout_ms` | int | `30000` | 等待超时时间（毫秒） |
| `click_row_before_paste` | bool | `false` | 粘贴前是否需要点击行 |
| `click_wait_ms` | int | `500` | 点击行后等待时间（毫秒） |
| `paste_method` | string | `"fill"` | 粘贴方式：`fill` / `type` / `press_ctrl_v` |
| `submit_selector` | string | `null` | 粘贴后点击的提交/保存按钮选择器（null=不提交） |
| `submit_wait_ms` | int | `1000` | 提交后等待时间（毫秒） |
| `extra_wait_ms` | int | `0` | 额外等待时间 |
| `viewport` | object | `null` | 浏览器视口大小 |

---

## 3. Cookie 配置

两个系统使用不同的 Cookie，这是脚本的核心隔离机制。Playwright 通过不同的 Browser Context 实现Cookie隔离。

### 3.1 字符串格式（简单）

直接将浏览器中的 Cookie 字符串填入：

```json
{
  "cookies": "session_id=abc123; token=xyz789; user_id=10086"
}
```

**获取方式**：浏览器开发者工具 (F12) -> Network -> 选中请求 -> Request Headers -> Cookie

### 3.2 对象数组格式（精确控制）

```json
{
  "cookies": [
    {
      "name": "session_id",
      "value": "abc123",
      "domain": "system-a.example.com",
      "path": "/",
      "httpOnly": true,
      "secure": true
    }
  ]
}
```

### 3.3 文件路径格式

将 Cookie 保存到文件，配置中填写路径：

```json
{
  "cookies": "./cookies_a.json"
}
```

文件内容可以是 JSON 数组或 cookie 字符串。

---

## 4. 选择器获取方法

### 4.1 获取 CSS 选择器

1. 在浏览器中打开目标页面
2. 按 F12 打开开发者工具
3. 右键点击目标元素 -> 检查 (Inspect)
4. 在 Elements 面板中右键点击元素 -> Copy -> Copy selector

### 4.2 常见选择器示例

**表格行选择器**：
```css
/* 标准表格 */
table tbody tr

/* 带特定 class 的表格 */
table.data-table tbody tr

/* 列表项 */
div.list-item

/* 自定义行容器 */
div[data-role="row"]
```

**单元格选择器**（相对于行元素）：
```css
/* 第2列 */
td:nth-child(2)

/* 带特定 class 的单元格 */
td.cell-name

/* 特定属性的单元格 */
td[data-field="order_no"]
```

**输入框选择器**（相对于行元素）：
```css
/* 行内的 input */
td:nth-child(3) input

/* 带 placeholder 的 input */
input[placeholder="请输入..."]

/* textarea */
td:nth-child(4) textarea

/* 特定 class 的输入框 */
input.form-input
```

### 4.3 验证选择器

在浏览器控制台中使用以下命令验证选择器是否正确：

```javascript
// 检查行数量
document.querySelectorAll("table tbody tr").length

// 检查第一行的单元格文本
document.querySelector("table tbody tr:first-child td:nth-child(2)").textContent

// 检查第一行的输入框
document.querySelector("table tbody tr:first-child td:nth-child(3) input")
```

---

## 5. 粘贴方式说明

| 方式 | 说明 | 适用场景 |
|------|------|----------|
| `fill` | 直接设置 input 的 value（Playwright 原生方法） | 大多数标准 input/textarea |
| `type` | 模拟键盘逐字输入 | 需要触发前端事件（如 Vue/React 的 onChange） |
| `press_ctrl_v` | 模拟 Ctrl+V 粘贴 | 需要触发 paste 事件的富文本编辑器 |

**推荐**：先用 `fill` 尝试，如果 B 系统的输入框没有正确接收值，换用 `type`。

---

## 6. 工作流图解

```
┌─────────────────────────────────────────────────────┐
│                    启动浏览器                         │
│         创建两个 Browser Context（Cookie隔离）        │
└──────────────┬──────────────────┬───────────────────┘
               │                  │
        ┌──────▼──────┐   ┌──────▼──────┐
        │  Context A  │   │  Context B  │
        │  (A的Cookie) │   │  (B的Cookie) │
        └──────┬──────┘   └──────┬──────┘
               │                  │
        ┌──────▼──────┐   ┌──────▼──────┐
        │  打开A页面   │   │  打开B页面   │
        └──────┬──────┘   └──────┬──────┘
               │                  │
               │   ┌──────────────┘
               │   │
    ┌──────────▼───▼──────────┐
    │    循环: row = 0..N     │
    │                         │
    │  1. A: 定位第row行      │
    │  2. A: 提取单元格文本    │
    │  3. B: 定位第row行      │
    │  4. B: 填入输入框       │
    │  5. (可选) B: 点击保存   │
    │  6. 等待 delay_ms       │
    │                         │
    └─────────────────────────┘
               │
        ┌──────▼──────┐
        │  输出汇总报告 │
        └─────────────┘
```

---

## 7. 断点续传

如果脚本中途中断（网络问题、页面崩溃等），可以使用 `--start-row` 参数从指定行继续：

```bash
# 假设第 5 行（0-based 索引 4）开始失败，从第 5 行继续
python cross_system_transfer.py --config config.json --start-row 4
```

脚本会在 `output/` 目录生成 `transfer_summary_*.json` 汇总文件，记录成功/失败行号。

---

## 8. 常见问题排查

### Q: Cookie 设置后仍然跳转到登录页

- 确认 Cookie 的 `domain` 字段与实际域名匹配
- 检查是否遗漏了关键 Cookie（如 `session_id`、`token`）
- 尝试使用对象数组格式，确保 `httpOnly` 和 `secure` 属性正确

### Q: 选择器找不到元素

- 使用 `wait_selector` 等待页面完全加载
- 增加 `extra_wait_ms` 等待时间
- 在浏览器控制台验证选择器是否正确
- 某些系统使用动态 class 名，尝试用 `data-*` 属性或结构选择器

### Q: 粘贴后值消失

- 将 `paste_method` 从 `fill` 改为 `type`
- 检查是否有前端验证阻止了输入
- 确认 `input_selector` 选中的是正确的输入框

### Q: 表格行数不匹配

- A 和 B 的 `row_selector` 可能选中了不同的元素
- 确保两个系统的行数量一致
- 如果 B 系统行数不足，可能需要先在 B 中添加空行

### Q: 页面需要翻页

- 当前脚本假设所有行在单个页面内可见
- 如需翻页支持，可在 `click_row_before_copy` 设置为 `true`，并在到达页面底部时手动配置翻页逻辑
- 或者增大 `viewport` 高度使所有行可见

---

## 9. 安全注意事项

- **不要将包含 Cookie 的 config.json 提交到版本控制**
- 在 `.gitignore` 中添加 `config.json` 和 `cookies_*.json`
- 使用完毕后及时清理 output 目录中的截图（可能包含敏感数据）
- Cookie 有时效性，过期后需要重新获取
