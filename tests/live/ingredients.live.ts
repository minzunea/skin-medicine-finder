import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

test('실제 타이레놀과 판콜의 아세트아미노펜 중복을 확인한다', async ({ app, screen }) => {
  await app.open('/');
  await expect(screen.getByText('샘플 모드', { exact: true })).not.toBeVisible();
  await screen.getByLabel('약 이름').fill('타이레놀정500');
  await screen.getByRole('button', '검색').tap();
  await screen.getByRole('button', '타이레놀정500밀리그람(아세트아미노펜) 선택').tap();
  await screen.getByLabel('약 이름').fill('판콜에스');
  await screen.getByRole('button', '검색').tap();
  await screen.getByRole('button', '판콜에스내복액 선택').tap();
  await screen.getByRole('link', '선택한 약 비교').tap();
  await screen.getByRole('link', '동일성분 비교 열기').tap();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByRole('status')).toContainText('선택한 모든 약의 성분 확인 완료');
  await expect(screen.getByText('아세트아미노펜', { exact: true })).toBeVisible();
  await expect(screen.getByRole('listitem').filter({ has: screen.getByText('아세트아미노펜', { exact: true }) })).toContainText('판콜에스내복액');
});
