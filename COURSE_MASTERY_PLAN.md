# Course Mastery Plan

目标只保留四个：

1. 提取一门课的所有内容
2. 保存到 Google Drive
3. 保存到 NotebookLM
4. 用 NotebookLM 生学习计划

---

## 一句话产品定义

给我一个课程主页 URL，例如 `CS61C` 或 `CMU 15-213`，系统自动把这门课尽可能完整地抓下来，整理到 Drive，再导入一个对应的 NotebookLM notebook，最后生成一份这门课的学习计划。

---

## 最小心智模型

不要 `topic / 多课程 / 候选课程 / ranking / bundle`。

只保留三个对象：

### 1. Course

一门课本身。

字段：

- `course_id`
- `course_title`
- `course_url`
- `status`
- `drive_folder_id`
- `drive_folder_url`
- `notebook_id`
- `notebook_url`

### 2. Module

课程里的一个模块或栏目。

典型值：

- `syllabus`
- `lecture`
- `lab`
- `assignment`
- `reading`
- `exam`
- `project`

字段：

- `module_id`
- `module_kind`
- `module_title`
- `module_url`
- `status`

### 3. Resource

真正要保存和导入的文件。

字段：

- `resource_id`
- `module_id`
- `title`
- `url`
- `resource_type`
- `local_path`
- `drive_file_id`
- `notebook_source_id`

---

## 最小状态机

只保留课程级状态：

- `initialized`
- `extracted`
- `uploaded`
- `imported`
- `planned`
- `failed`

模块级状态：

- `discovered`
- `captured`
- `failed`

资源级状态：

- `discovered`
- `downloaded`
- `uploaded`
- `imported`
- `failed`

---

## 最小执行流程

```mermaid
flowchart TD
    A["course init <url>"] --> B["extract"]
    B --> C["coverage check"]
    C --> D["upload to drive"]
    D --> E["sync to notebooklm"]
    E --> F["generate learning plan"]
```

---

## 四个命令模型

系统最终应该围绕这四步组织，而不是很多散命令。

### 1. `course init`

输入：

- 课程 URL
- 可选课程名

输出：

- 建立 course session

示例：

```bash
uv run notebook course init "https://www.cs.cmu.edu/~213/"
```

### 2. `course extract`

输入：

- 当前课程

做的事：

- 从课程首页和结构页发现 module
- 从 module 里发现全部资源
- 下载资源到本地
- 生成 coverage

输出：

- module 列表
- resource 列表
- coverage 摘要

示例：

```bash
uv run notebook course extract --json
```

### 3. `course upload`

输入：

- 当前课程已下载资源

做的事：

- 建课程 Drive 文件夹
- 上传所有资源

输出：

- Drive folder
- 已上传资源计数

示例：

```bash
uv run notebook course upload --json
```

### 4. `notebook sync`

输入：

- 当前课程已上传或已下载资源

做的事：

- 创建课程 notebook
- 把资源逐个导入 NotebookLM
- source title 带模块前缀

输出：

- notebook_id
- notebook_url
- imported source 列表

示例：

```bash
uv run notebook notebook sync --json
```

### 5. `plan generate`

输入：

- 当前课程 notebook

做的事：

- 用 NotebookLM 生成这门课的学习计划

输出：

- 学习阶段
- 推荐顺序
- 第一周/前几步建议

示例：

```bash
uv run notebook plan generate --json
```

虽然写了 5 个命令，但本质还是四个目标：

- extract
- upload
- sync
- plan

`course init` 只是准备动作。

---

## 模块识别策略

为了“提取一门课所有内容”，系统必须优先识别课程结构，而不是只找 PDF。

优先找这些页面或关键词：

- syllabus
- schedule
- lectures
- labs
- homework
- assignments
- projects
- readings
- exams
- recitation

然后在这些页面里继续抓：

- pdf
- ppt/pptx
- doc/docx
- txt/md/html

如果页面本身是高价值内容，也可以保留为 text/html source。

---

## 导入到 NotebookLM 的规则

不要把 source 名字做得太随意。

统一格式：

- `[Syllabus] Course Overview`
- `[Lecture 01] Introduction`
- `[Lecture 02] Machine Model`
- `[Lab 01] Data Lab`
- `[Assignment 01] Bits and Bytes`
- `[Exam Review] Midterm Topics`

这样 NotebookLM 里天然有课程结构。

---

## 学习计划模型

学习计划不需要复杂。

只保留三层：

### 1. Foundation

- syllabus
- course overview
- 前几节 lecture

### 2. Core Path

- 主体 lecture
- 对应 labs / assignments

### 3. Review

- exam review
- summary
- weak spots

输出格式：

- `phase`
- `objective`
- `sources`
- `next_action`

---

## 现在应该删掉的复杂性

以下内容先不要：

- 多门课 topic 组合
- 候选课程 ranking
- 多课 learning bundle
- topic-level harness
- 复杂 agent 分工

如果以后要加，也必须在“单课全流程稳定”之后。

---

## 第一阶段实现顺序

按这个顺序做：

1. `course init`
2. `course extract`
3. `course coverage`
4. `course upload`
5. `notebook sync`
6. `plan generate`

---

## Phase 1 验收标准

以 `CS61C` 或 `15-213` 为例，只要满足下面就算第一阶段成功：

- [ ] 能初始化一门课
- [ ] 能发现课程主要模块
- [ ] 能下载大部分核心资源
- [ ] 能上传到一个课程 Drive 文件夹
- [ ] 能创建一个课程 NotebookLM notebook
- [ ] 能把资源导入 NotebookLM
- [ ] 能生成一份学习计划

---

## 对代码的直接含义

当前代码应该收缩成这些模块：

- `course session`
- `extractor`
- `drive uploader`
- `notebook sync`
- `plan generator`

如果某个模块不服务这四个目标，就先删或降级。
