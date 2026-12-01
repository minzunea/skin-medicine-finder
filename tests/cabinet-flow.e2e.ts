import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

const TYLENOL = '타이레놀정500밀리그람(아세트아미노펜)';
const CHILD_TYLENOL = '어린이타이레놀산160밀리그램(아세트아미노펜)';

function inDays(days: number) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date.toISOString().slice(0, 10);
}

test('검색 결과를 상비약함에 추가하고, 수정 모달에서 유효기간을 넣어 임박 상태를 확인한 뒤 삭제한다', async ({ app, screen }) => {
  await app.open('/?q=타이레놀&by=name');
  await screen.getByRole('button', `${TYLENOL} 상비약함에 추가`).tap();
  await expect(screen.getByText('상비약함에 추가됨', { exact: true })).toBeVisible();

  await screen.getByRole('link', '내 상비약함').tap();
  await expect(screen.getByText(TYLENOL, { exact: true })).toBeVisible();
  await expect(screen.getByText('유효기간 미입력', { exact: true }).first()).toBeVisible();

  await screen.getByRole('button', `${TYLENOL} 설정`).tap();
  await screen.getByRole('button', '수정하기').tap();
  await expect(screen.getByRole('heading', '약 정보 수정하기')).toBeVisible();
  await screen.getByLabel('유효기간 (선택)').fill(inDays(10));
  await screen.getByRole('button', '상비약함에 저장').tap();
  await expect(screen.getByText('임박', { exact: true })).toBeVisible();
  await expect(screen.getByText('만료 0건, 임박 1건', { exact: true })).toBeVisible();

  await screen.getByRole('button', `${TYLENOL} 설정`).tap();
  await screen.getByRole('button', `${TYLENOL} 상비약함에서 삭제`).tap();
  await expect(screen.getByText('등록한 약이 없습니다', { exact: false })).toBeVisible();
});

test('품목기준코드 없이 등록 모달로 직접 등록한다', async ({ app, screen }) => {
  await app.open('/cabinet');
  await screen.getByRole('button', '등록하기').tap();
  await expect(screen.getByRole('heading', '약 등록하기')).toBeVisible();
  await screen.getByLabel('약 이름').fill('수동 등록 테스트약');
  await screen.getByLabel('메모 (선택)').fill('안방 서랍');
  await screen.getByRole('button', '상비약함에 저장').tap();

  await expect(screen.getByText('수동 등록 테스트약', { exact: true })).toBeVisible();
  await expect(screen.getByText('안방 서랍', { exact: false })).toBeVisible();

  await screen.getByRole('button', '수동 등록 테스트약 설정').tap();
  await screen.getByRole('button', '수동 등록 테스트약 상비약함에서 삭제').tap();
  await expect(screen.getByText('등록한 약이 없습니다', { exact: false })).toBeVisible();
});

test('상비약함에 등록된 약을 비교용으로 선택해 약 비교 화면으로 이동한다', async ({ app, screen, browser }) => {
  await app.open('/?q=타이레놀&by=name');
  await screen.getByRole('button', `${TYLENOL} 상비약함에 추가`).tap();
  await screen.getByRole('button', `${CHILD_TYLENOL} 상비약함에 추가`).tap();

  await screen.getByRole('link', '내 상비약함').tap();
  await screen.getByRole('button', `${TYLENOL} 비교하기`).tap();
  await expect(screen.getByText('비교할 약을 하나 더 선택해 주세요.', { exact: true })).toBeVisible();

  await screen.getByRole('button', `${CHILD_TYLENOL} 비교하기`).tap();
  await screen.getByRole('link', '선택한 약 비교하기 →').tap();
  await expect(browser).toHaveURL(/\/compare/);
  await expect(screen.getByText(TYLENOL, { exact: true })).toBeVisible();
  await expect(screen.getByText(CHILD_TYLENOL, { exact: true })).toBeVisible();
});
