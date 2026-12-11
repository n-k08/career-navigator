import { describe, expect, it } from 'vitest'
import { safeHref, splitList, statuses } from './api'
describe('untrusted links and editable list data', () => {
  it('rejects executable and relative URLs from imported listings', () => { expect(safeHref('javascript:alert(1)')).toBeUndefined(); expect(safeHref('data:text/html,test')).toBeUndefined(); expect(safeHref('https://example.com/job')).toBe('https://example.com/job') })
  it('normalizes user lists without creating empty skills', () => { expect(splitList(' Python, SQL, , Docker ')).toEqual(['Python', 'SQL', 'Docker']) })
  it('provides every application state', () => { expect(statuses).toEqual(['Saved', 'Preparing', 'Applied', 'Assessment', 'Interview', 'Offer', 'Rejected', 'Withdrawn']) })
})
