"""APScheduler 定时同步（Mock）。

默认关闭；开启后仅周期性刷新只读看板，不执行任何写操作。
"""

from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler

from app.config import Settings
from app.domains.mvp_dashboard.service import DashboardService

logger = logging.getLogger("lotmi.scheduler")


def start_scheduler(settings: Settings, dashboard: DashboardService) -> Optional[BackgroundScheduler]:
    if not settings.enable_scheduler:
        logger.info("定时同步默认关闭；设置 ENABLE_SCHEDULER=true 可开启")
        return None
    scheduler = BackgroundScheduler()

    def sync_once() -> None:
        try:
            data = dashboard.get_dashboard(limit=20)
            logger.info(
                "Mock 定时同步完成 products=%s orders=%s",
                len(data.products.items),
                len(data.orders.items),
            )
        except Exception:
            logger.exception("Mock 定时同步失败")

    scheduler.add_job(
        sync_once,
        "interval",
        minutes=settings.scheduler_interval_minutes,
        id="lotmi-mock-dashboard-sync",
        replace_existing=True,
    )
    scheduler.start()
    return scheduler


def stop_scheduler(scheduler: Optional[BackgroundScheduler]) -> None:
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
