# Course Model Design Notes

这份文档整理了我们围绕 `course` 学习模型的整轮讨论，目标不是描述当前代码，而是从第一性原理出发，定义一个更适合深度学习、任务推进和 NotebookLM 编排的课程模型。

---

## 1. 背景

最初系统的目标很简单：

1. 提取一门课的所有内容
2. 保存到 Google Drive
3. 保存到 NotebookLM
4. 用 NotebookLM 生学习计划

这条链路已经被打通，但实际使用后暴露出几个问题：

- NotebookLM 很快会把整门课压缩成一个总览，细节被抹平
- 当我们继续追问时，它会把整门课的内容混在一起回答，不够聚焦
- assignment / lab / exam 并没有被当成真正的学习单元，而只是原始材料的一部分
- 系统更像“把材料送进去”，而不像“帮人把课学懂”

因此我们开始重新思考：`course` 的本质到底是什么，系统的核心交互应该怎么设计。

---

## 2. 最早的简单模型

最开始我们把系统压成了最小工程模型：

```text
Course
  -> Module
  -> Resource
```

对应含义：

- `Course`
  一门课本身
- `Module`
  课程中的一个栏目或分段，例如 `lecture`、`lab`、`assignment`
- `Resource`
  真正下载、上传、导入的文件

这个模型适合解决基础流水线问题：

- 如何抓资源
- 如何分类
- 如何存 session
- 如何上传 Drive
- 如何同步 NotebookLM

但它有明显缺陷：

- 它更像“文件管理模型”，不是“学习模型”
- 它能表示材料，但不能表示学习过程
- 它能表示来源，但不能表示问题
- 它没有输出和反馈的位置

---

## 3. 第一次升级：让课程不只是资源集合

随着使用 NotebookLM 的体验变多，我们意识到一个 `course` 不能只是“一堆 PDF”。

从第一性原理看，`course` 应该是：

**一个为了让学习者完成能力迁移而组织起来的知识训练系统。**

于是我们把课程拆成六层：

### 3.1 目标层

课程想把你变成什么样的人。

包括：

- 学习目标
- 能力目标
- 先修要求
- 课程边界

### 3.2 知识层

课程到底在讲哪些东西。

包括：

- 核心概念
- 主题分块
- 概念依赖关系
- 术语体系

### 3.3 结构层

课程如何把知识按顺序展开。

包括：

- week / unit / module / lecture
- 顺序与依赖
- 里程碑

### 3.4 证据层

课程用什么材料承载知识。

包括：

- lecture slides
- notes
- readings
- assignments
- labs
- exams

### 3.5 训练层

课程如何逼你真正掌握。

包括：

- assignment
- lab
- exam
- project
- quiz

### 3.6 反馈层

课程如何判断你学会了没有，并帮助你纠正。

包括：

- rubric
- sample solution
- hints
- common mistakes
- revision loop

这个阶段的结论是：

```text
Course
= Goals
+ Knowledge
+ Structure
+ Evidence
+ Training
+ Feedback
```

这比 `Course / Module / Resource` 更接近真实教学系统，但仍然太大，不适合直接转成核心交互。

---

## 4. 第二次化简：从学习交互角度看 Course

我们接着尝试从“用户如何与课程交互”而不是“课程有哪些组成部分”来压缩模型。

第一版交互化模型是：

```text
Course
  -> Map
  -> Unit
  -> Coach
  -> Check
```

### 4.1 `Map`

课程地图。

回答：

- 这门课讲什么
- 顺序是什么
- 当前在哪
- 哪些内容重要

### 4.2 `Unit`

当前正在学的单元。

可以是：

- lecture
- topic
- assignment
- lab
- exam

### 4.3 `Coach`

围绕当前 unit 的互动助教。

典型模式：

- `overview`
- `hint`
- `debug`
- `solution`

### 4.4 `Check`

围绕当前 unit 的掌握度检查。

包括：

- quiz
- self-test
-变式题

这个模型很适合解释为什么我们需要：

- 课程大纲
- 课程地图
- scoped interaction
- per-task quiz

但它有一个明显缺口：

**没有显式位置放学习者自己的输出。**

---

## 5. 第三次修正：加入 Output，给 Exam 正确位置

我们很快意识到，上面的模型过于偏“输入”和“系统反馈”，没有把“学习者自己产出答案”放进来。

而 `exam` 之所以关键，不只是因为它是一类材料，而是因为它是高强度的输出场景。

因此模型修正为：

```text
Course
  -> Map
  -> Task
  -> Output
  -> Feedback
```

### 5.1 `Map`

全局导航层。

### 5.2 `Task`

当前要解决的问题。

可以是：

- lecture 理解任务
- assignment
- lab
- exam

### 5.3 `Output`

学习者必须产出的东西。

包括：

- 解题步骤
- 对概念的解释
- 推导
- 代码
- 模拟考试答案
- 错题订正

### 5.4 `Feedback`

对输出进行评价和修正。

包括：

- 对错
- 漏点
- 提示
- rubric
- 标准答案对照

这一阶段的关键结论：

- `exam` 不是普通 unit，而是高约束输出场景
- 学习系统如果没有 `Output`，模型就是残的

但这个模型仍然少了一个重要阶段：

**在 Attempt 之前，学习者必须先有输入和理解。**

---

## 6. 第四次修正：显式加入输入阶段

我们继续修正，发现学习闭环不应该只包含“作答和反馈”，还必须包含“为了当前任务而摄入材料”的动作。

于是学习闭环被重新定义为：

```text
Orient -> Study -> Attempt -> Review -> Reinforce
```

### 6.1 `Orient`

先定向，不是直接学。

回答：

- 我现在在哪
- 这一块和整门课的关系是什么
- 为什么现在学这个

### 6.2 `Study`

真正的输入阶段。

回答：

- 我需要先看什么
- 当前 task 需要哪些前置知识
- 哪些材料最值得先读
- 最小背景材料是什么

### 6.3 `Attempt`

开始自己产出。

### 6.4 `Review`

拿反馈和修正。

### 6.5 `Reinforce`

做巩固和迁移。

包括：

- quiz
- 变式题
- 错题训练
- 下一任务推荐

这一版已经非常接近学习循环，但仍然把 `Task` 看成一个现成对象。

接下来我们意识到：真实学习里，`task` 很多时候并不是现成的。

---

## 7. 第五次修正：Task 不是静态对象，而是问题与材料之间的缺口

这是整轮讨论里最重要的修正之一。

我们发现，真实学习中有两种相反方向，而且大多数时候是混合的：

### 7.1 材料驱动

你手里有很多材料，但不知道会被考什么。

典型问题：

- 这里面哪些是重点
- 可能会怎么考
- 我应该围绕这些材料提炼出哪些问题

这是：

**Material -> Question**

### 7.2 问题驱动

你手里有很多题目，但不知道去哪里找答案。

典型问题：

- 这道题考什么
- 该看哪些讲义
- 需要哪些前置知识

这是：

**Question -> Material**

### 7.3 真正的结论

`Task` 不是一个固定文件，也不是一条固定题目。

更准确地说：

**Task = 当前问题与当前可用材料之间尚未被打通的缺口。**

所以更底层的模型应该是：

```text
Course
  -> Materials
  -> Questions
  -> Mapping
  -> Output
  -> Feedback
```

这里最关键的是：

### `Materials`

所有可供学习和检索的材料。

### `Questions`

所有待理解、待回答、待解决的问题。

### `Mapping`

学习系统的核心职责：

- `material -> likely questions`
- `question -> relevant materials`

### `Output`

学习者的作答与产出。

### `Feedback`

对输出和理解的评价。

这个阶段的核心结论：

**学习系统的本质不是“内容管理”，也不是“题目管理”，而是 `Material <-> Question` 的双向映射。**

---

## 8. 关于 assignment / lab / exam 的统一视角

我们原本尝试区分：

- assignment
- lab
- exam

后来发现这种区分不是最核心的。

因为三者虽然形式不同，但在学习行为上很相似，都要求：

- 理解题目要求
- 拆解任务
- 找出前置知识
- 知道常见坑
- 逐步推进，而不是一次答完

因此我们达成的统一观点是：

**assignment / lab / exam 都可以被当作同一种 `task`。**

区别只体现在约束强弱，而不是模型类型。

### 8.1 它们共有的学习结构

对任意 task，都需要：

1. 理解它在问什么
2. 找到相关材料
3. 建立背景知识
4. 尝试自己作答
5. 获得反馈
6. 做进一步训练

### 8.2 为什么不再强区分题型

如果只从文件类别区分：

- assignment 是一个 PDF
- exam 是一个 PDF
- lab 也是一个 PDF

这对学习帮助不大。

更有价值的是统一成：

- 一个待攻克的 challenge
- 一组相关材料
- 一轮输入 / 输出 / 反馈循环

### 8.3 统一后的 NotebookLM 编排策略

我们测试后认为，最适合的统一 workflow 是：

```text
Task Dossier -> Task Ask -> Task Quiz
```

#### `Task Dossier`

不是原题，也不是 quiz，而是一个专题说明书。

固定回答：

1. 这题到底在问什么
2. 可以拆成哪些子问题
3. 需要哪些前置知识
4. 常见坑是什么
5. 应该如何逐步推进

#### `Task Ask`

围绕单个 task 的互动助教。

模式包括：

- `overview`
- `hint`
- `debug`
- `solution`

#### `Task Quiz`

用于掌握度检查，不是第一次理解任务的主载体。

---

## 9. NotebookLM 编排上的关键经验

这一轮讨论和实验还得出几个很重要的产品结论。

### 9.1 整门课级别的问答容易失焦

如果不做范围控制，NotebookLM 很容易：

- 快速给整门课总结
- 把多个单元混在一起回答
- 缺少深入局部问题的能力

因此我们确认：

**所有深入交互都必须尽量 source-scoped。**

也就是：

- 总览问题可以 whole-course
- 深入问题必须缩到具体 source / task

### 9.2 `quiz mode` 不是万能主载体

我们曾经考虑：能不能让 `quiz mode` 承载 exam，甚至承载所有 task。

结论是：

- `exam` 很适合以 quiz 为主
- 但 assignment / lab / exam 的学习过程不能只靠 quiz

原因：

- quiz 擅长检查掌握度
- quiz 不擅长解释题目结构
- quiz 不擅长讲前置知识和常见坑
- quiz 不擅长提供分层提示

因此更好的方案是：

```text
report + ask + quiz
```

其中：

- `report` 负责建任务地图
- `ask` 负责互动推进
- `quiz` 负责掌握验证

### 9.3 课程级和任务级必须分层

因此我们逐渐收敛出两层对象：

#### `Course layer`

负责：

- 整门课地图
- 课程大纲
- 知识结构图
- 全局导航

#### `Task layer`

负责：

- 单个 assignment / lab / exam 的专题化学习
- 单任务的输入、输出、反馈

一句话：

**`course` 是导航层，`task` 是深入层。**

---

## 10. 我们最终收敛出的第一性原理模型

如果只保留最底层、最通用、最能解释整个系统的结构，我们最后收敛到下面这组核心概念：

```text
Course
  -> Materials
  -> Questions
  -> Mapping
  -> Output
  -> Feedback
```

再从学习行为角度看，则是：

```text
Orient -> Study -> Attempt -> Review -> Reinforce
```

这两种写法并不冲突，它们分别回答不同问题：

### 10.1 结构模型回答

系统里有哪些核心对象。

- Materials
- Questions
- Mapping
- Output
- Feedback

### 10.2 行为模型回答

用户如何在这些对象之间行动。

- Orient
- Study
- Attempt
- Review
- Reinforce

---

## 11. 从第一性原理模型到产品对象

为了后续真正落地产品，我们把这些抽象层继续压缩成几个更直接的对象。

### 11.1 `Course`

整门课的容器，负责全局导航。

它应该承载：

- 课程元信息
- 课程大纲
- 课程知识图谱 / 结构图
- 所有材料集合
- 所有 task 来源

### 11.2 `Material`

所有输入材料。

例如：

- lecture
- notes
- reading
- assignment PDF
- lab PDF
- exam PDF

### 11.3 `Question`

所有待回答或待理解的问题。

例如：

- 这讲的重点是什么
- 这题在考什么
- 我该先学什么
- 这道题怎么做

### 11.4 `Task Session`

一个问题与一组材料被绑定后的学习工作单元。

包括：

- 当前问题
- 相关材料
- 当前模式
- 当前阶段

### 11.5 `Output`

用户当前的回答、解题、解释、代码或其他产出。

### 11.6 `Feedback`

系统对 output 的评价、纠错和下一步建议。

---

## 12. 从模型推导出的核心交互

如果只保留最核心的交互动作，系统应该支持下面这几类：

### 12.1 从材料找问题

问题形态：

- 这些 lecture 里可能会考什么
- 我应该围绕这堆材料练什么

本质：

```text
Material -> Question
```

### 12.2 从问题找材料

问题形态：

- 这道题需要看哪几讲
- 这个 assignment 的答案线索在哪

本质：

```text
Question -> Material
```

### 12.3 为当前问题组织输入

问题形态：

- 在做这题前，我最该先看什么
- 需要哪些前置概念

本质：

```text
Study
```

### 12.4 自己尝试输出

问题形态：

- 我先做
- 我先解释
- 我先写解法

本质：

```text
Attempt
```

### 12.5 拿反馈并修正

问题形态：

- 帮我看错在哪
- 给我一个 hint
- 给我 rubric

本质：

```text
Review
```

### 12.6 再练一轮

问题形态：

- 出一题类似的
- 只练我薄弱的点
- 生成下一轮 quiz

本质：

```text
Reinforce
```

---

## 13. 对系统设计的直接启发

基于这轮讨论，我们形成了几个明确的产品设计原则。

### 13.1 不再把系统核心定义成“导入文件”

导入只是底层能力，不是产品核心。

产品核心应该是：

- 建地图
- 找问题
- 找材料
- 组织学习循环

### 13.2 不再把 assignment / lab / exam 完全分成三种学习模型

它们可以共享同一种 task 学习结构，只是在约束上不同。

### 13.3 NotebookLM 的主要价值不是“快速总结整门课”

而是：

- 课程级：构建地图
- task 级：做 scoped 的解释、提示、批改和自测

### 13.4 真正的系统核心不是材料，也不是题目，而是映射

也就是：

**什么材料能回答什么问题，什么问题需要什么材料。**

---

## 14. 我们最终推荐的极简产品骨架

如果未来要继续落地实现，一个比较稳的骨架是：

```text
Course
  -> Course Outline
  -> Course Map
  -> Material Set
  -> Task Set

Task
  -> Task Dossier
  -> Study Inputs
  -> Attempt
  -> Review
  -> Quiz / Reinforce
```

其中：

### `Course Outline`

课程大纲，帮助 `Orient`

### `Course Map`

课程知识结构图，帮助建立概念依赖

### `Task Dossier`

任务专题说明书，帮助 `Study`

### `Attempt / Review / Reinforce`

帮助实现完整的学习闭环

---

## 15. 最后的总结

这轮讨论最重要的结论有四个。

### 15.1 `course` 不是网页，也不是文件夹

它是一个为了让学习者获得能力而组织起来的知识训练系统。

### 15.2 `task` 不是固定对象

它更像是：

**问题与材料之间尚未被打通的缺口。**

### 15.3 学习系统不能只建模输入，也不能只建模输出

它必须同时建模：

- 输入材料
- 待回答问题
- 学习者输出
- 反馈循环

### 15.4 真正的核心不是分类，而是映射与循环

所以最终模型可以用两句话记住：

#### 结构层

```text
Materials <-> Questions -> Output -> Feedback
```

#### 行为层

```text
Orient -> Study -> Attempt -> Review -> Reinforce
```

这两句基本概括了我们整轮打磨后的课程模型。
