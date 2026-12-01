// node --test tests/test_cabinet_status.cjs
// 외부 패키지 없이 Node 내장 테스트러너로 cabinet.js의 상태 분류 순수 함수만 확인한다.
const test = require('node:test');
const assert = require('node:assert');
const Cabinet = require('../app/static/cabinet.js');

test('만료일이 오늘보다 이전이면 만료', () => {
  assert.strictEqual(Cabinet.classifyStatus('2026-11-30', '2026-12-01'), 'expired');
});

test('만료일이 오늘이면 만료가 아니라 임박(0일 남음)', () => {
  assert.strictEqual(Cabinet.classifyStatus('2026-12-01', '2026-12-01'), 'soon');
});

test('만료일이 오늘+30일이면 경계값 포함으로 임박', () => {
  assert.strictEqual(Cabinet.classifyStatus('2026-12-31', '2026-12-01'), 'soon');
});

test('만료일이 오늘+31일이면 정상', () => {
  assert.strictEqual(Cabinet.classifyStatus('2027-01-01', '2026-12-01'), 'ok');
});

test('유효기간이 비어 있으면 미입력', () => {
  assert.strictEqual(Cabinet.classifyStatus('', '2026-12-01'), 'unset');
});

test('정렬 순서는 만료 → 임박 → 미입력 → 정상', () => {
  const today = '2026-12-01';
  const items = [
    { item_seq: 'ok', expiry_date: '2027-06-01' },
    { item_seq: 'unset', expiry_date: '' },
    { item_seq: 'expired', expiry_date: '2026-11-01' },
    { item_seq: 'soon', expiry_date: '2026-12-10' },
  ];
  const sorted = Cabinet.sortItems(items, today).map(item => item.item_seq);
  assert.deepStrictEqual(sorted, ['expired', 'soon', 'unset', 'ok']);
});
