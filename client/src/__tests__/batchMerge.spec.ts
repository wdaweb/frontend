/**
 * 期別合併測試：Render 沒有重新部署時，前台快照中較新的報名人數仍要顯示出來
 */
import { describe, expect, it } from 'vitest'
import type { AdmissionBatch } from '../types'
import { mergeFresherBatches } from '../utils/batchMerge'

function batch(overrides: Partial<AdmissionBatch>): AdmissionBatch {
  return {
    id: 3,
    batch_name: '前端網頁技術與AI應用（第 1 期）',
    total_hours: 920,
    enroll_start_date: '2026-11-16',
    enroll_end_date: '2027-02-16',
    screening_date: '2027-02-25',
    training_start_date: '2027-04-01',
    training_end_date: '2027-09-20',
    planned_trainees: 24,
    applicants_count: 1,
    apply_url: 'https://its.taiwanjobs.gov.tw/Course/Detail?ID=167125',
    course_code: '167125',
    dynamic_status: 'open',
    status_override: 'auto',
    click_count: 0,
    sort_order: 1,
    last_synced_at: '2026-11-20T16:40:00Z',
    ...overrides,
  }
}

describe('mergeFresherBatches', () => {
  it('快照同步時間較新時，採用快照的人數與同步時間，保留 API 的名稱與狀態', () => {
    const live = [batch({ batch_name: '後台自訂名稱', status_override: 'open', click_count: 9 })]
    const snapshot = [batch({ applicants_count: 5, last_synced_at: '2026-11-29T12:58:00Z', dynamic_status: 'upcoming' })]
    const [merged] = mergeFresherBatches(live, snapshot)
    expect(merged?.applicants_count).toBe(5)
    expect(merged?.last_synced_at).toBe('2026-11-29T12:58:00Z')
    expect(merged?.batch_name).toBe('後台自訂名稱')
    expect(merged?.status_override).toBe('open')
    expect(merged?.dynamic_status).toBe('open')
    expect(merged?.click_count).toBe(9)
  })

  it('API 較新或相同時維持 API 資料', () => {
    const live = [batch({ applicants_count: 8, last_synced_at: '2026-11-30T13:00:00Z' })]
    const snapshot = [batch({ applicants_count: 5, last_synced_at: '2026-11-29T12:58:00Z' })]
    expect(mergeFresherBatches(live, snapshot)[0]?.applicants_count).toBe(8)
  })

  it('快照沒有的期別與沒有同步時間的快照不影響 API 資料', () => {
    const live = [batch({}), batch({ id: 2, course_code: '159269', applicants_count: 38 })]
    const snapshot = [batch({ last_synced_at: null, applicants_count: 99 })]
    const merged = mergeFresherBatches(live, snapshot)
    expect(merged.map((b) => b.applicants_count)).toEqual([1, 38])
  })
})
