# Batch Lane

Batch Lane 把多个 `asyncio` 请求合成一次推理。你只需要写一个异步函数，接收一批输入，按原顺序返回每行的结果。

[English](README.md) · [交互时间轴](https://sensmon3.github.io/batch-lane/?lang=zh) · [调度规则](docs/policy.md)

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

这段代码在仓库根目录就能运行，只用 Python 3.11 或更新版本的标准库。在其他项目里使用前，先执行 `python -m pip install .`。

单条请求用 `engine.submit(value, shape=key, tokens=length, deadline=when)`，返回一个 Future。多条请求可以先提交，再一起等待。每提交一条就等它返回，会错过合批的机会。

- 只有能一起计算的输入才共用一个 `shape`。如果模型或数据类型不同，也要把这些差别写进键里。
- 调度器轮流处理各个就绪队列。每批既限制行数，也限制补齐后的 token 总量。
- `deadline` 用的是事件循环时钟上的绝对时间。队列满时，提交会立即抛出 `QueueFull`。

## 查看分批结果

```sh
python -m lab.stdlib
```

这个例子依次提交英文、西班牙文、英文三段文本。两段英文合在一起算，西班牙文单独算。调用方按提交顺序拿到三个长度 `[3, 6, 5]`。

每条请求都可以单独取消，不影响同批的其他请求。还在排队的那一行可以省掉，已经交给后端的计算可能仍会跑完。[取消测试](docs/experiment.zh-CN.md#取消或超时后哪些行仍然会算)里有 6 条请求取消、3 条超时，其中 3 行已经交给 CPU，最后还是算完了。

## 接入 ONNX Runtime

已有 ONNX 模型时，运行 `python -m pip install ".[cpu]"`，给 [OnnxCPU](batch_lane/onnx_cpu.py) 提供输入打包和输出解码函数。输入长度不一时，可以参考 [lab/rows.py](lab/rows.py) 里生成长度掩码的写法。

要复现性能测试，先安装实验依赖。程序会在内存里生成一个小型计算图，用掩码求每行的均方根，再逐行和标量计算结果核对。

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark
python -m lab.interruptions
python -m pytest -q
```

### CPU 计时

[这次 Windows 测试](docs/experiment.zh-CN.md)共用一个 ONNX Runtime 会话，每批最多 16 行。计时包含 Python 调度、输入打包和推理。

| 输入 | 最长等待 | 调用次数 | p95 延迟 |
| --- | ---: | ---: | ---: |
| 60 行分几次到达 | 0 ms | 9 | 0.98 ms |
| 60 行分几次到达 | 8 ms | 5 | 16.94 ms |
| 192 行同时到达 | 0 ms | 12 | 3.31 ms |
| 192 行同时到达 | 8 ms | 12 | 3.45 ms |

192 行一起到时，队列里的数据刚好能装满 12 批。只有分几次到的那组减少了调用次数。8 毫秒是调度器等新请求的时间上限，系统唤醒任务可能更晚，之后还要打包和计算。

## 许可

原创代码采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)。协议允许范围以外的商用需另行授权。适用范围和署名见 [NOTICE](NOTICE)。
