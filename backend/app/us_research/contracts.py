from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

DISCLAIMER_VERSION = '2026_11_v1'
DISCLAIMER = '本报告由 AI 生成，仅供一般研究与教育参考，不构成针对你的投资建议或买卖指令。数据可能延迟、缺失或出错，估算与分析不保证准确或未来表现。请核对原始资料并独立判断；投资可能损失本金。'
FOOTER = '仅供研究与教育参考，不构成投资建议（Not Financial Advice）。AI 内容可能有误，市场数据可能延迟；投资可能损失本金。'
STAGES = {
    'queued':'已加入队列，正在等待分析。',
    'fetching':'正在获取行情、最新财报和近期新闻……',
    'analyzing':'正在分析价格变化、财务表现和近期事件……',
    'validating':'正在核对数据来源并整理报告……',
    'completed':'分析完成。', 'partial':'报告已生成，部分数据暂不可用。',
    'failed':'分析未完成，请稍后重试。',
}

class ResearchError(Exception):
    def __init__(self, code, message, status=503, retryable=True, retry_after=None):
        self.code, self.message, self.status = code, message, status
        self.retryable, self.retry_after = retryable, retry_after
        super().__init__(code)

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class ToolResult(Strict):
    status: Literal['ok','missing','stale','failed']
    provider: str
    as_of: datetime | None
    fetched_at: datetime
    source_url: str | None
    reason_code: str | None
    data: Any

class Point(Strict):
    text: str = Field(min_length=1,max_length=200)
    evidence_ids: list[str]
    metric_refs: list[str]

class Summary(Strict):
    headline: str = Field(min_length=1,max_length=120)
    key_points: list[Point] = Field(max_length=3)

class Section(Strict):
    markdown: str = Field(min_length=1,max_length=500)
    evidence_ids: list[str]
    metric_refs: list[str]

class Sections(Strict):
    price_context: Section
    fundamentals: Section
    catalysts: Section
    risks: Section

class ModelReport(Strict):
    summary: Summary
    sections: Sections
