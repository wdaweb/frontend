"""產生前台離線快照與部署備份檔中的「招生期別」區塊。

sync_to_deploy（完整同步）與 sync_batches_daily（每日排程，只更新期別）共用，
確保兩者輸出格式一致，避免每次同步產生無意義的差異。
"""
import json
import re
from datetime import timezone as dt_timezone

from django.core import serializers
from django.core.serializers.json import DjangoJSONEncoder

from apps.cms.models import AdmissionBatch

DEFAULT_BATCHES_PATTERN = r'export const defaultBatches: AdmissionBatch\[\] = \[[\s\S]*?\n\]'


def ts_str(value):
    """輸出 TypeScript 單引號字串（與專案程式碼風格一致）"""
    escaped = str(value).replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n')
    return f"'{escaped}'"


def render_default_batches_block():
    """以資料庫中非隱藏期別產生 cmsDefaultSnapshots.ts 的 defaultBatches 區塊；無期別時回傳 None"""
    batches = list(AdmissionBatch.objects.exclude(status_override='hidden').order_by('sort_order', 'enroll_start_date'))
    if not batches:
        return None
    lines = ['export const defaultBatches: AdmissionBatch[] = [']
    for b in batches:
        screening_str = ts_str(b.screening_date) if b.screening_date else 'null'
        # 前台以同步時間判斷報名人數的時效，快照需一併保留
        synced_str = (
            ts_str(b.last_synced_at.astimezone(dt_timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'))
            if b.last_synced_at else 'null'
        )
        lines.extend([
            '\t{',
            f'\t\tid: {b.id},',
            f'\t\tbatch_name: {ts_str(b.batch_name)},',
            f'\t\ttotal_hours: {b.total_hours},',
            f'\t\tenroll_start_date: {ts_str(b.enroll_start_date)},',
            f'\t\tenroll_end_date: {ts_str(b.enroll_end_date)},',
            f'\t\tscreening_date: {screening_str},',
            f'\t\ttraining_start_date: {ts_str(b.training_start_date)},',
            f'\t\ttraining_end_date: {ts_str(b.training_end_date)},',
            f'\t\tplanned_trainees: {b.planned_trainees},',
            f'\t\tapplicants_count: {b.applicants_count},',
            f'\t\tapply_url: {ts_str(b.apply_url)},',
            f'\t\tcourse_code: {ts_str(b.course_code)},',
            f'\t\tdynamic_status: {ts_str(b.dynamic_status)},',
            f'\t\tstatus_override: {ts_str(b.status_override)},',
            f'\t\tclick_count: {b.click_count},',
            f'\t\tsort_order: {b.sort_order},',
            f'\t\tlast_synced_at: {synced_str},',
            '\t},',
        ])
    lines.append(']')
    return '\n'.join(lines)


def replace_default_batches(content):
    """將 TypeScript 原始碼中的 defaultBatches 區塊換成資料庫最新內容（content 需為 LF 換行）"""
    block = render_default_batches_block()
    if block is None:
        return content
    new_content, _ = re.subn(DEFAULT_BATCHES_PATTERN, lambda _m: block, content, count=1)
    return new_content


def _read_text(path):
    with open(path, 'r', encoding='utf-8', newline='') as f:
        raw = f.read()
    newline = '\r\n' if '\r\n' in raw else '\n'
    return raw.replace('\r\n', '\n'), newline


def _write_text(path, text, newline):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text.replace('\n', newline))


def update_snapshot_batches(snapshot_file):
    """只更新快照檔的 defaultBatches 區塊；回傳是否有變更"""
    content, newline = _read_text(snapshot_file)
    if not re.search(DEFAULT_BATCHES_PATTERN, content):
        raise ValueError(f"在 {snapshot_file} 中找不到 defaultBatches 區塊")
    new_content = replace_default_batches(content)
    if new_content == content:
        return False
    _write_text(snapshot_file, new_content, newline)
    return True


def format_fixture(objects):
    """以與 manage.py dumpdata --indent 2 相同的格式輸出 fixture 文字（LF 換行）"""
    body = ',\n'.join(json.dumps(o, indent=2, ensure_ascii=False, cls=DjangoJSONEncoder) for o in objects)
    return f'[\n{body}\n]\n'


def update_backup_batches(backup_file):
    """只把 cms_data_backup.json 中的招生期別換成資料庫最新內容，其餘資料不動；回傳是否有變更"""
    content, newline = _read_text(backup_file)
    objects = json.loads(content)
    fresh = json.loads(serializers.serialize(
        'json',
        AdmissionBatch.all_objects.order_by('pk'),
        use_natural_foreign_keys=True,
        use_natural_primary_keys=True,
    ))
    positions = [i for i, o in enumerate(objects) if o.get('model') == 'cms.admissionbatch']
    insert_at = positions[0] if positions else len(objects)
    kept = [o for o in objects if o.get('model') != 'cms.admissionbatch']
    insert_at -= sum(1 for p in positions if p < insert_at)
    merged = kept[:insert_at] + fresh + kept[insert_at:]
    new_content = format_fixture(merged)
    if new_content == content:
        return False
    _write_text(backup_file, new_content, newline)
    return True
