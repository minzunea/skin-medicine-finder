import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

test('약 이름 검색에서 고른 약을 비교하고 선택을 수정한다', async ({ app, screen }) => {
  await app.open('/');
  await screen.getByLabel('약 이름').fill('샘플');
  await screen.getByRole('button', '검색').tap();
  await expect(screen.getByRole('status')).toContainText('검색 결과 4개');
  await screen.getByRole('button', '샘플 단일제 A 선택').tap();
  await screen.getByRole('button', '샘플 복합제 B 선택').tap();
  await screen.getByRole('link', '선택한 약 비교').tap();
  await screen.getByRole('link', '동일성분 비교 열기').tap();
  await expect(screen.getByLabel('샘플 단일제 A')).toBeChecked();
  await expect(screen.getByLabel('샘플 복합제 B')).toBeChecked();
  await screen.getByRole('button', '중복 확인').tap();
  await expect(screen.getByText('가상 유효성분 가', { exact: true })).toBeVisible();
  await screen.getByRole('link', '약 선택 수정').tap();
  await screen.getByRole('button', '샘플 복합제 B 제거').tap();
  await screen.getByRole('link', '선택한 약 비교').tap();
  await screen.getByRole('link', '동일성분 비교 열기').tap();
  await expect(screen.getByLabel('샘플 단일제 A')).toBeChecked();
  await expect(screen.getByLabel('샘플 복합제 B')).not.toBeChecked();
});

test('빈 검색어와 결과 없음을 구분한다', async ({ app, screen }) => {
  await app.open('/?q=');
  await expect(screen.getByRole('alert')).toContainText('약 이름을 입력');
  await screen.getByLabel('약 이름').fill('없는약이름');
  await screen.getByRole('button', '검색').tap();
  await expect(screen.getByRole('status')).toContainText('검색 결과 0개');
  await expect(screen.getByText('검색 결과가 없습니다.', { exact: true })).toBeVisible();
});
