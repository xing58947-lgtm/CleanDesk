"""仅当前会话有效的文件夹定时任务。"""
from languages import tr
import time
import organizer as core


class Task:
    def __init__(self, plan, minutes, auto=False):
        if minutes not in (1, 5, 15, 30, 60, 120):
            raise ValueError(tr('请选择有效间隔', 'Select a valid interval.'))
        self.folder = plan.root
        self.identity = plan.identity
        self.rules = tuple(core.RULES.items())
        self.keywords = core.KEYWORDS.copy()
        self.auto = auto
        self.minutes = minutes
        self.next_run = time.monotonic() + minutes*60

    def check(self):
        if self.rules != tuple(core.RULES.items()) or self.keywords != core.KEYWORDS:
            raise ValueError(tr('分类规则已变化，请重新设置定时任务', 'Rules changed. Set up the schedule again.'))
        if core.check_root(self.folder) != self.identity:
            raise ValueError(tr('目标文件夹已更换，请重新选择', 'Folder replaced. Select it again.'))
        plan = core.scan(self.folder)
        if plan.identity != self.identity:
            raise ValueError(tr('扫描期间目标文件夹发生变化', 'Folder changed during scan.'))
        cutoff = time.time_ns() - 120_000_000_000
        names = {i.name for i in plan.items if not i.problem and i.signature[3] <= cutoff}
        if self.auto and names:
            return core.organize(plan,names)
        return len(names), []
