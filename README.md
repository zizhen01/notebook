# notebook

这个项目现在只做两件事：

1. 把一门课从头到尾整理进 NotebookLM
2. 把 assignment / lab / exam 统一成可深入学习的 `task`

目标只有四步：

1. 提取一门课的全部内容
2. 上传到 Google Drive
3. 同步到 NotebookLM
4. 让 NotebookLM 生成课程大纲和 task 专题材料

NotebookLM 集成已经不再走 Playwright 网页自动化，统一通过 [`notebooklm-py`](https://github.com/teng-lin/notebooklm-py) CLI 完成。

## 最小模型

- `Course`
  一门课本身
- `Module`
  课程里的栏目，比如 `lecture`、`lab`、`assignment`
- `Resource`
  最终被下载、上传、导入的文件

本地 session 只保存当前这一门课：

```text
~/.config/notebook/session.json
```

## 安装

```bash
uv sync
```

## 认证

### Google Drive

```bash
brew install googleworkspace-cli
gws auth setup
gws auth login
```

### NotebookLM

```bash
uv run notebook auth notebooklm-login
```

检查状态：

```bash
uv run notebook auth status
uv run notebook auth status --json
```

## 快速开始

### 1. 初始化一门课

```bash
uv run notebook course init "https://www.cs.cmu.edu/~213/"
```

### 2. 提取课程内容

```bash
uv run notebook course extract
```

非交互模式：

```bash
uv run notebook course extract --select-mode all --json
```

支持的选择模式：

- `interactive`
- `all`
- `pdf`
- `lecture`

### 3. 查看覆盖情况

```bash
uv run notebook course status
uv run notebook course coverage
```

### 4. 上传到 Drive

```bash
uv run notebook course upload
```

### 5. 同步到 NotebookLM

```bash
uv run notebook notebook sync
uv run notebook notebook status
```

### 6. 生成学习计划

```bash
uv run notebook plan generate
```

如果要把学习计划落到指定路径：

```bash
uv run notebook plan generate --output ./csapp-study-guide.md
```

### 7. 继续问 NotebookLM

```bash
uv run notebook notebook ask "给我一个 8 周学习路径"
uv run notebook notebook ask "总结 Lecture 1" --module "Lecture 01"
uv run notebook notebook ask "只根据 lab 资料，列出我应该先补的前置知识" --kind lab
```

## V2 Task 模式

`assignment / lab / exam` 不再区别对待，统一叫 `task`。

每个 task 都建议走三步：

1. `task build`
2. `task ask`
3. `task quiz`

### 先生成课程大纲

```bash
uv run notebook course outline
uv run notebook course outline --json
```

### 生成课程知识结构图

```bash
uv run notebook course map
uv run notebook course map --json
```

### 列出所有 task

```bash
uv run notebook task list
uv run notebook task list --json
uv run notebook task list --kind assignment
```

### 给某个 task 生成专题说明书

```bash
uv run notebook task build assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b
```

### 用教练模式和某个 task 互动

```bash
uv run notebook task ask assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b --mode overview
uv run notebook task ask assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b --mode hint
uv run notebook task ask assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b --mode debug
uv run notebook task ask assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b --mode solution
```

### 给某个 task 生成自测题

```bash
uv run notebook task quiz assignment-assignment-01-32fe9f4b-339b-4e79-b9e1-da958c42e12b --difficulty hard --quantity more
```

## 命令

### course

- `notebook course init <url>`
- `notebook course status`
- `notebook course extract`
- `notebook course coverage`
- `notebook course upload`
- `notebook course outline`
- `notebook course map`

### notebook

- `notebook notebook sync`
- `notebook notebook status`
- `notebook notebook ask <question>`

### task

- `notebook task list`
- `notebook task build <task_ref>`
- `notebook task ask <task_ref>`
- `notebook task quiz <task_ref>`

### plan

- `notebook plan generate`

### auth

- `notebook auth status`
- `notebook auth notebooklm-login`

## JSON 输出

关键命令都支持 `--json`，适合外部 agent 调用：

```bash
uv run notebook course status --json
uv run notebook course extract --select-mode all --json
uv run notebook course upload --json
uv run notebook course outline --json
uv run notebook course map --json
uv run notebook notebook sync --json
uv run notebook task list --json
uv run notebook task build <task_ref> --json
uv run notebook task ask <task_ref> --json
uv run notebook task quiz <task_ref> --json
uv run notebook plan generate --json
```

失败时的输出结构：

```json
{
  "ok": false,
  "error": {
    "code": "NO_ACTIVE_SESSION",
    "message": "No active course session. Run 'notebook course init <url>' first.",
    "details": {}
  }
}
```

## 当前边界

现在明确不做这些复杂度：

- 多门课 topic 聚合
- 课程发现和 ranking
- 复杂 agent runtime
- NotebookLM 网页 UI 自动化

当前推荐主路径：

`course init -> extract -> upload -> notebook sync -> course outline -> course map -> task build -> task ask -> task quiz`
