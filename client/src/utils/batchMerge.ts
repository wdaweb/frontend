import type { AdmissionBatch } from '@/types'

/**
 * 以同步時間較新的一方為準，合併後端 API 與前台離線快照的期別官方資料。
 *
 * 報名人數由本機每日排程從台灣就業通抓取後 push：前台快照隨 GitHub Pages 穩定部署，
 * 但 Render 偶爾沒有自動部署，API 會停在舊資料。因此同一課程代碼若快照的 last_synced_at 較新，
 * 就用快照的人數與日期；名稱、排序、狀態覆寫等後台設定仍以 API 為準，dynamic_status 也沿用後端即時計算。
 */
const OFFICIAL_FIELDS = [
  'total_hours',
  'enroll_start_date',
  'enroll_end_date',
  'screening_date',
  'training_start_date',
  'training_end_date',
  'planned_trainees',
  'applicants_count',
  'last_synced_at',
] as const

function syncedTime(batch: AdmissionBatch): number {
  const time = batch.last_synced_at ? new Date(batch.last_synced_at).getTime() : NaN
  return Number.isNaN(time) ? 0 : time
}

export function mergeFresherBatches(live: AdmissionBatch[], snapshot: AdmissionBatch[]): AdmissionBatch[] {
  const snapshotByCode = new Map(snapshot.map((b) => [b.course_code, b]))
  return live.map((batch) => {
    const snap = snapshotByCode.get(batch.course_code)
    if (!snap || syncedTime(snap) <= syncedTime(batch)) return batch
    const official = Object.fromEntries(OFFICIAL_FIELDS.map((field) => [field, snap[field]])) as Partial<AdmissionBatch>
    return { ...batch, ...official }
  })
}
