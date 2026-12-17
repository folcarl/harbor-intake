"""Deterministic intake, with allowlisted fixture values only."""
import re
from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

LABELS = ["称呼", "出生年月", "意向区域", "工作类型", "车辆", "到岗时间", "配送经验"]
FIELDS = ["name_token", "birth_ym", "area_text", "job_type", "has_ebike", "start_text", "experience_text"]
STEPS = [
    ("怎么称呼你？", {"小舟": "mock_name_1", "阿禾": "mock_name_2"}),
    ("你在哪年哪月出生？", {"1998 年 5 月": "1998-05", "91 年 5 月": "1991-05", "2018 年 5 月": "2018-05"}),
    ("你更希望在哪一带工作？", {"云港街道": "云港街道", "花桥街道": "花桥街道"}),
    ("你想怎样安排工作？", {"全职": "fulltime", "兼职": "parttime", "还没想好": "undecided"}),
    ("你有自己的电动车吗？", {"有车": True, "暂时没有": False}),
    ("你最早什么时候能到岗？", {"本周": "本周", "下周": "下周", "还没确定": "待确认"}),
    ("以前做过配送吗？", {"第一次尝试": "无", "有半年经验": "半年", "一年以上": "一年以上"})
]
POLICIES = {
    "需要带什么？": ("请带上预约编号，按预约时段到接待台。", "北港站到访说明", "v2.1"),
    "没有车可以吗？": ("可以先预约。车辆使用方式请在现场与站点确认。", "北港站车辆问答", "v1.3")
}
SLOTS = {"北港站 · 09:00": "2030-01-02T09:00:00+08:00", "北港站 · 14:00": "2030-01-02T14:00:00+08:00"}
STATION = UUID("fa60d561-f038-47b1-b309-9a05cdc27694")
VERSION = "demo-v1"
TTL = 900
END = {"end_minor", "handoff"}
Action = Literal["show_stations", "booking_confirmed", "handoff", "end_minor"]


class Progress(BaseModel):
    done: int
    total: int = 7
    fields: list[str]


class Citation(BaseModel):
    document: str
    version: str


class Reply(BaseModel):
    reply: str
    quick_replies: list[str]
    progress: Progress
    actions: list[Action]
    display: list[str] = Field(default_factory=list)
    citation: Citation | None = None
    appointment: str | None = None
    booking_ref: str | None = None
    mode: str = "mock"


class Flow:
    def __init__(self, channel, consent_at):
        self.id = uuid4()
        self.channel = channel
        self.consent_at = consent_at
        self.created = datetime.now(timezone.utc)
        self.answers = []
        self.state = "collecting"
        self.slot = None
        self.booking_ref = None
        self.mode = "mock"
        self.latest = self.response()

    def response(self, note=None, citation=None, actions=None):
        count = len(self.answers)
        if self.state == "end_minor":
            prompt, buttons = "谢谢你的关注。本次演示已结束，无需继续填写。", []
            actions = ["end_minor"]
        elif self.state == "handoff":
            prompt, buttons = "已转入人工咨询演示。可查看或删除本次填写的信息。", []
            actions = ["handoff"]
        elif self.slot:
            prompt, buttons = "预约成功", ["改约", "取消预约"]
            actions = ["booking_confirmed"]
        elif count == 7:
            prompt = "请核对报名信息，再查询到访政策或选择面试时段。"
            buttons = [*POLICIES, *SLOTS]
            actions = ["show_stations"]
        else:
            prompt, choices = STEPS[count]
            buttons = list(choices)
        return Reply(reply=note or prompt, quick_replies=buttons, progress=Progress(
                     done=count, fields=FIELDS[:count]), actions=actions or [],
                     display=[f"{name} · {a}" for name, a in zip(LABELS, self.answers)],
                     citation=citation, appointment=self.slot, booking_ref=self.booking_ref, mode=self.mode)

    def step(self, raw, model):
        text = raw.strip()
        if self.state in END:
            return self.response()
        if text == "转人工":
            self.state = "handoff"
            return self.response()
        # Drop unrecognized text before the model boundary. No raw inputs are persisted.
        if re.search(r"(?:\d[ -]?){7,}|[\w.]+@[\w.-]+", text):
            return self.response("无需提供号码或联系方式。请直接选择下方选项。")
        if text in POLICIES:
            answer, doc, version = POLICIES[text]
            return self.response(answer + " 仅供演示，以现场确认为准。",
                                 Citation(document=doc, version=version))
        if text.startswith("政策：") or "收入" in text or "保底" in text:
            self.state = "handoff"
            return self.response("未查到可引用的规定，已转人工咨询演示。")
        if self.slot:
            if text in {"改约", "取消预约"}:
                self.slot = None
                self.booking_ref = None
                self.state = "complete"
            return self.response()
        count = len(self.answers)
        if count == 7:
            if text in SLOTS:
                self.slot = text
                self.booking_ref = "D-" + uuid4().hex[:10].upper()
                self.state = "booked"
            return self.response()
        choices = STEPS[count][1]
        if text not in choices:
            return self.response("请使用本页的模拟选项。" + STEPS[count][0])
        if count == 1:
            year, month = map(int, choices[text].split("-"))
            today = date.today()
            if (year + 18, month) > (today.year, today.month):
                self.state = "end_minor"
                self.answers.clear()
                return self.response()
            if (year + 18, month) == (today.year, today.month):
                self.state = "handoff"
                return self.response()
        try:
            model({"field": FIELDS[count], "choice_id": list(choices).index(text)})
        except TimeoutError:
            self.mode = "form"
        self.answers.append(text)
        if len(self.answers) == 7:
            self.state = "complete"
        return self.response()

    def snapshot(self):
        fields = {FIELDS[i]: STEPS[i][1][v] for i, v in enumerate(self.answers)}
        return {"id": str(self.id), "source_channel": self.channel, "status": self.state,
                "consent_version": VERSION, "consent_at": self.consent_at.isoformat(),
                "fields": fields, "station_id": str(STATION) if self.slot else None,
                "booking_ref": self.booking_ref, "slot_start": SLOTS.get(self.slot), "created_at": self.created.isoformat()}
