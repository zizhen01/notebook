# CSAPP 学习地图

> 基于 NotebookLM 分析 CMU 15-213 / Berkeley CS61C / MIT 6.1810 / Stanford CS107 生成

---

## 第1章：计算机系统漫游
- **核心概念：** 操作系统接口、进程、内存模型抽象、编译与链接过程
- **讲义：**
  - CMU 15-213: `01-overview.pdf`
  - Stanford CS107: `Lecture1.pdf`, `UnixProgrammingTools.pdf`
- **依赖：** 无（起点）

---

## 第2章：信息的表示和处理
- **核心概念：** 位、字节、无符号与补码整数、浮点数、C 语言类型转换陷阱
- **讲义：**
  - CMU 15-213: `02-bits-bytes-ints.pdf`
- **依赖：** 第1章

---

## 第3章：程序的机器级表示
- **核心概念：** 汇编语言 (x86-64)、寄存器、栈帧、过程调用、控制流
- **讲义：**
  - CMU 15-213: `03-machine-alpha.pdf`, `04-machine-control.pdf`, `05-machine-procedures.pdf`
  - Stanford CS107: `gdb_refcard.pdf`, `x86-64-reference.pdf`
- **依赖：** 第2章

---

## 第4章：处理器体系结构
- **核心概念：** 指令集架构 (ISA)、流水线、数据与控制冒险
- **讲义：**
  - MIT 6.1810: `book-riscv-rev3.pdf`
- **依赖：** 第2、3章

---

## 第5章：优化程序性能
- **核心概念：** 编译器优化限制、内存混叠 (Memory Aliasing)、循环展开、指令级并行
- **讲义：**
  - CMU 15-213: `15-optimization.pdf`
- **依赖：** 第3、4章

---

## 第6章：存储器层次结构
- **核心概念：** 空间与时间局部性、SRAM/DRAM、Cache 映射与操作
- **讲义：**
  - CMU 15-213: `09-memory-hierarchy.pdf`, `10-cache-memories.pdf`
- **依赖：** 第3章

---

## 第7章：链接
- **核心概念：** 静态链接、动态链接、共享库、符号解析
- **讲义：**
  - CMU 15-213: `07-linking.pdf`
- **依赖：** 第3章

---

## 第8章：异常控制流
- **核心概念：** 异常、陷阱 (Traps)、进程上下文切换、系统调用、信号
- **讲义：**
  - CMU 15-213: `16-processes.pdf`, `17-ecf.pdf`
  - MIT 6.1810: `book-riscv-rev3.pdf`（第4章 Traps and system calls）
- **依赖：** 第3、7章

---

## 第9章：虚拟内存
- **核心概念：** 地址翻译、页表、TLB、内存保护、动态内存分配 (malloc/free)
- **讲义：**
  - CMU 15-213: `11-vm-concepts.pdf`, `12-vm-details.pdf`, `13-malloc-basic.pdf`
  - MIT 6.1810: `book-riscv-rev3.pdf`（第3章 Page tables）
- **依赖：** 第3、6、8章

---

## 第10章：系统级 I/O
- **核心概念：** 文件系统抽象、文件描述符、缓冲区缓存
- **讲义：**
  - MIT 6.1810: `l-fs1.pdf`
- **依赖：** 第8章

---

## 第11章：网络编程
- **核心概念：** 客户端-服务器模型、IP 地址解析、套接字接口 (Sockets)
- **讲义：**
  - CMU 15-213: `19-fs_netprog1.pdf`, `20-netprog2.pdf`
- **依赖：** 第10章

---

## 第12章：并发编程
- **核心概念：** 基于进程/事件/线程的服务器模型、竞争条件 (Races)、同步机制 (Locks)
- **讲义：**
  - CMU 15-213: `21-concprog.pdf`
  - MIT 6.1810: `book-riscv-rev3.pdf`（第6章 Locking & Races）
- **依赖：** 第8、9、11章

---

## 章节依赖图

```
1 → 2 → 3 → 4 → 5
            ↓
            6 → 9 → 10 → 11 → 12
            ↓   ↑
            7   8 ────────────↗
                ↑
                3
```

## 推荐学习顺序

1 → 2 → 3 → 6 → 7 → 8 → 9 → 4 → 5 → 10 → 11 → 12
