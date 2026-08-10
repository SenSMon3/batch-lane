# Batch Lane

[English](README.md)

Batch Lane 把可以一起计算的异步请求合成一批，交给模型一次处理。每个调用方都有自己的 `Future`，其中一条取消或超时，同批其他请求照常返回。

<p align="center">
  <a href="docs/index.html?lang=zh"><img src="docs/batching.svg" width="600" alt="16 条输入合成一个批次，只调用一次 ONNX Runtime。"></a>
</p>

[追踪一次 CPU 调用](docs/index.html?lang=zh) · [调度规则](docs/policy.md) · [实验方法](docs/experiment.md)

拖动橙色滑杆，跟着一条请求看它和谁一起进了模型。切换“同时到达”和“分波到达”，再比较立即组批和等 8 毫秒的差别。

## 不接模型，先跑一遍

核心代码只用 Python 3.11 及以上版本的标准库。在仓库根目录运行下面的命令。

```sh
python -m lab.stdlib
```

在其他项目里用时，先执行 `python -m pip install .`。自己写一个异步处理函数，按输入顺序为每行返回一个结果即可。

```python
import asyncio
from batch_lane import Batcher, Limits

async def score(batch):
    return [sum(row) for row in batch.values]

async def main():
    limits = Limits(max_batch_size=8, max_padded_tokens=256, max_wait_s=0.003)
    async with Batcher(score, limits) as engine:
        rows = [[1, 2], [3], [4, 5, 6]]
        results = await engine.map(rows, shape=lambda _: "sum", tokens=len)
    print(results)  # [3, 3, 15]

asyncio.run(main())
```

单条请求用 `engine.submit(value, shape=key, tokens=length, deadline=when)`。能放进同一批的输入才应该共用一个 `shape` 键。调度器会轮流处理已经就绪的队列，同时限制每批行数和补齐后的 token 总量。

`deadline` 使用事件循环的绝对时间。队列已满时，提交会立即抛出 `QueueFull`。

## 在 CPU 上试 ONNX Runtime

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark --json measurements.json
python -m lab.interruptions
python -m pytest -q
```

打开 `docs/index.html`，选择刚生成的 `measurements.json`。

实验在内存里生成一个小型 ONNX 计算图，用掩码算每行的均方根，再逐行和标量计算结果核对。耗时包含 Python 调度、输入打包和 CPU 调用。机器配置、系统计时精度和请求到达节奏都会影响结果。

[取消请求后，哪些行还会送进模型？](docs/experiment.md#which-rows-still-get-computed)

已有 ONNX 模型时，安装 `python -m pip install ".[cpu]"`，再给 [OnnxCPU](batch_lane/onnx_cpu.py) 提供输入打包和输出解码函数。[示例适配器](lab/rows.py)里有长度掩码的写法。
