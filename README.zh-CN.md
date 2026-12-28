# Batch Lane

Batch Lane 把能一起计算的多个 `asyncio` 请求合成一批，交给后端一次处理。每个请求各有一个 Future，可以单独取结果或取消。

[English](README.md) · [查看分批过程](https://sensmon3.github.io/batch-lane/?lang=zh&view=race) · [调度规则](docs/policy.md)

## 按语言分批

需要 Python 3.11 或更高版本。在仓库根目录运行 `python -m lab.stdlib` 就能看分批结果。要在别的项目里用，先执行 `python -m pip install .`。核心模块只用标准库。

```python
import asyncio
from batch_lane import Batcher, Limits

async def lengths(batch):
    return [len(text) for text in batch.values]

async def main():
    jobs = [("en", "one"), ("es", "cuatro"), ("en", "three")]
    limits = Limits(max_batch_size=2, max_padded_tokens=16, max_wait_s=0.005)
    async with Batcher(lengths, limits) as engine:
        pending = [
            engine.submit(text, shape=lang, tokens=len(text))
            for lang, text in jobs
        ]
        print(await asyncio.gather(*pending))  # [3, 6, 5]
    print(engine.snapshot().batches)  # 2

asyncio.run(main())
```

这里用语言作为分组条件。第一条和第三条都是英文，合起来调一次 `lengths`。西班牙语那条单独算。`gather` 按提交顺序返回三个结果。

同一个服务跑多个模型时，可以用 `(model, dtype)` 分组。示例按字符数算长度，接分词器时要传编码后的 token 数。比如 `"one"` 和 `"three"` 放在一起，短的补到 5 个字符，这批就占 10 个位置。

## 等待和取消

- 一次提交多条请求时，先全部提交再等结果。手上已有一组输入，也可以直接用 `engine.map`。
- `max_wait_s` 控制凑一批最多等多久。单条请求的 `deadline` 要用事件循环的时钟，比如 `asyncio.get_running_loop().time() + 0.05`。队列满了会立即抛出 `QueueFull`。
- 还在排队时取消，位置会马上空出来。已经交给后端的那一批会继续算完。详见[取消和超时测试](docs/experiment.zh-CN.md)。

## 用 ONNX Runtime 跑推理

先执行 `python -m pip install ".[cpu]"`，再给 [OnnxCPU](batch_lane/onnx_cpu.py) 传入 ONNX 文件路径或模型字节、输出名、输入打包函数 `feeds` 和输出解码函数 `decode`。[lab/rows.py](lab/rows.py) 里有变长输入的掩码示例。

每批最多 16 条。60 条请求分几次送到时，多等 8 毫秒，后端从调用 9 次降到 5 次，代价是 p95 延迟上升。192 条一起到时，两种设置都能装满每一批。

| 输入 | 最长等待 | 调用次数 | p95 延迟 |
| --- | ---: | ---: | ---: |
| 60 条分批到达 | 0 ms | 9 | 0.98 ms |
| 60 条分批到达 | 8 ms | 5 | 16.94 ms |
| 192 条同时到达 | 0 ms | 12 | 3.31 ms |
| 192 条同时到达 | 8 ms | 12 | 3.45 ms |

[这次 Windows 测试](docs/experiment.zh-CN.md) 用的是一个计算均方根的小模型，计时包含调度、打包和推理。在仓库根目录执行下面的命令可以重跑测试，逐条核对结果。

```sh
python -m pip install ".[lab,dev]"
python -m lab.example
python -m lab.benchmark
python -m lab.interruptions
python -m pytest -q
```

## 许可

原创代码采用 [PolyForm Noncommercial 1.0.0](LICENSE.md)。协议允许范围以外的商用需另行授权。适用范围和署名见 [NOTICE](NOTICE)。
