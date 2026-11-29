"""每日排程用：只同步台灣就業通期別與報名人數，並更新部署備份檔與前台快照中的期別資料。

與 sync_to_deploy 的差別：
- 只動「招生期別」，不重新匯出整個資料庫，避免把本機尚未完成的其他編輯一併發布。
- 不更新快取版本、不改 build.sh、不跑 npm build，沒有變更時檔案完全不動。

結束代碼：0 = 完成（不論有無變更）；2 = 連不上台灣就業通；1 = 其他錯誤。
由 scheduler/daily-batch-sync.ps1 呼叫，再由該腳本負責 commit 與 push。
"""
import os
import sys

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.cms.services.batch_sync import (
    fetch_live_batches,
    push_batches_to_remote,
    upsert_synced_batches,
)
from apps.cms.services.deploy_snapshot import update_backup_batches, update_snapshot_batches


class Command(BaseCommand):
    help = "每日排程：同步台灣就業通期別與報名人數，只更新 cms_data_backup.json 與前台快照中的期別"

    def handle(self, *args, **options):
        repo_root = os.path.dirname(settings.BASE_DIR)
        backup_file = os.path.join(repo_root, "cms_data_backup.json")
        snapshot_file = os.path.join(repo_root, "client", "src", "data", "cmsDefaultSnapshots.ts")

        details, err = fetch_live_batches()
        if err or details is None:
            self.stderr.write(f"台灣就業通連線失敗：{err}")
            sys.exit(2)

        res = upsert_synced_batches(details, had_active_courses=len(details) > 0)
        if res.get("errors"):
            self.stderr.write("期別寫入失敗：" + "；".join(res["errors"]))
            sys.exit(1)
        for b in res.get("synced_batches", []):
            self.stdout.write(f"期別 {b.get('course_code')}：報名 {b.get('applicants')} 人 / 招訓 {b.get('planned')} 人")

        # 有設定 CRON_SECRET_TOKEN 時，直接推送到 Render，網站不必等部署即可更新
        if os.getenv("CRON_SECRET_TOKEN", "").strip() and details:
            try:
                push_res = push_batches_to_remote(details)
                self.stdout.write(f"已推送至 Render：{push_res.get('message')}")
            except Exception as push_err:
                self.stdout.write(f"推送 Render 略過（將由 git push 後的部署更新）：{push_err}")

        try:
            backup_changed = update_backup_batches(backup_file)
            snapshot_changed = update_snapshot_batches(snapshot_file)
        except Exception as e:
            self.stderr.write(f"更新備份檔或快照失敗：{e}")
            sys.exit(1)

        if backup_changed or snapshot_changed:
            self.stdout.write("期別資料已更新：cms_data_backup.json、cmsDefaultSnapshots.ts")
        else:
            self.stdout.write("期別資料無變更")
