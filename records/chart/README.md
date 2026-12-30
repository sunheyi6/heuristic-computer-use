# Douyin chart checks

On 2026-12-30 the [first policy](01/policy.py) failed with `ImportError: time`. The [second policy](02/policy.py) passed after one view. Four checks of that policy matched the official top 20 by rank, title and displayed heat across **two distinct chart editions**.

| Check | Width (px) | Chart update (UTC+8) | Errors |
| --- | ---: | --- | ---: |
| [Mobile](check-mobile/check.json) | 412 | 21:17:25 | 0 |
| [Portable](check-portable/check.json) | 1280 | 21:17:25 | 0 |
| [Refresh](check-refresh/check.json) | 1280 | 21:17:25 | 0 |
| [Later](check-later/check.json) | 1280 | 21:21:25 | 0 |

Run this Python snippet from this directory to check the policy hashes, timestamps and recorded verdicts.

```python
from hashlib import sha256
import json
from pathlib import Path

for stage in ("01", "02"):
    score = json.loads(Path(stage, "score.json").read_bytes())
    assert sha256(Path(stage, "policy.py").read_bytes()).hexdigest() == score["policy_sha256"]
    assert bool(score["errors"]) == (stage == "01")

checks = [json.loads(p.read_bytes()) for p in Path(".").glob("check-*/check.json")]
assert len(checks) == 4 and len({c["updated_at"] for c in checks}) == 2
for check in checks:
    assert check["policy_sha256"] == score["policy_sha256"]
    assert check["updated_at"] == check["reference_updated_at"] and not check["errors"]
```

Source snapshot `715e4fd`. The two scores omit the page URL and any traceback. The four checks retain historical filenames as references. Raw pages, scripts for live collection and chart contents are excluded, so individual titles and heat values cannot be regraded here.

<details>
<summary>中文翻译</summary>

## 抖音榜单核验

2026 年 12 月 30 日，[第一轮策略](01/policy.py)因 `ImportError: time` 失败。[第二轮策略](02/policy.py)一次查看即通过。该策略的四次核验覆盖**两个不同榜期**，前 20 名的名次、标题及页面显示热度均与同榜期官方数据相符。

| 核验 | 宽度（像素） | 榜单更新时间（北京时间） | 错误数 |
| --- | ---: | --- | ---: |
| [移动端](check-mobile/check.json) | 412 | 21:17:25 | 0 |
| [独立脚本](check-portable/check.json) | 1280 | 21:17:25 | 0 |
| [刷新](check-refresh/check.json) | 1280 | 21:17:25 | 0 |
| [稍后再测](check-later/check.json) | 1280 | 21:21:25 | 0 |

在本目录执行上方 Python 代码即可核对策略哈希、时间戳及核验结论。

文件来自 `715e4fd`。两份评分已移除页面网址和错误栈。四份核验记录保留历史文件名供追溯。此处未收录原始页面、线上采集脚本或实际榜单内容，因此无法重新逐条评判标题与热度。

</details>
