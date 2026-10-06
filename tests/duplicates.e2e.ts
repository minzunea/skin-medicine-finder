import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

async function openComparison(app, screen) {
  await app.open('/compare');
  await screen.getByRole('link', '동일성분 비교 열기').tap();
  await expect(screen.getByRole('heading', '동일성분 중복 확인')).toBeVisible();
  await expect(screen.getByText('샘플 모드', { exact: true })).toBeVisible();
}

test('복합제의 중복 성분과 약 이름을 표시한다', async ({ app, screen }) => {
  await openComparison(app, screen);
  await screen.getByLabel('샘플 단일제 A').check();
  await screen.getByLabel('샘플 복합제 B').check();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByRole('status')).toContainText('선택한 모든 약의 성분 확인 완료');
  await expect(screen.getByText('가상 유효성분 가', { exact: true })).toBeVisible();
  await expect(screen.getByRole('listitem').filter({ hasText: '가상 유효성분 가' })).toContainText('샘플 복합제 B');
  await expect(screen.getByLabel('샘플 단일제 A')).toBeChecked();
});

test('중복 없는 결과와 미확인 결과를 구분한다', async ({ app, screen }) => {
  await openComparison(app, screen);
  await screen.getByLabel('샘플 단일제 A').check();
  await screen.getByLabel('샘플 단일제 C').check();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByText('조회한 자료에서 동일성분 중복이 없습니다.', { exact: true })).toBeVisible();
  await screen.getByLabel('샘플 복합제 B').check();
  await screen.getByLabel('샘플 성분 미확인 D').check();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByRole('status')).toContainText('검사 미완료');
  await expect(screen.getByRole('heading', '성분 미확인')).toBeVisible();
  await expect(screen.getByText('가상 유효성분 가', { exact: true })).toBeVisible();
});

test('선택 개수 오류와 알 수 없는 약을 처리한다', async ({ app, screen }) => {
  await openComparison(app, screen);
  await screen.getByLabel('샘플 단일제 A').check();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByRole('alert')).toContainText('서로 다른 약을 2~5개');
  await app.open('/compare/duplicates?check=1&item_seq=SAMPLE-A&item_seq=UNKNOWN');
  await expect(screen.getByRole('status')).toContainText('검사 미완료');
  await expect(screen.getByRole('listitem')).toHaveText('UNKNOWN');
});
