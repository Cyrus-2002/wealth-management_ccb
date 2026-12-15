"""推荐引擎：只编排过滤、评分、解释和排序，不处理网络或 HTTP。"""

from .recommend import recommend

__all__ = ["recommend"]
