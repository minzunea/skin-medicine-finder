import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

const TYLENOL = '타이레놀정500밀리그람(아세트아미노펜)';
const PANKOL = '판콜에이내복액';

test('검색에서 고른 약을 동일성분 비교까지 전달하고 다시 수정한다', async ({ app, screen }) => {
  await app.open('/?q=타이레놀&by=name');
  await expect(screen.getByText('검색 결과 2건 · 1페이지', { exact: true })).toBeVisible();
  await screen.getByRole('link', `${TYLENOL} 선택`).tap();
  await screen.getByRole('button', '선택한 약 펼치기, 1개 선택됨').tap();
  await expect(screen.getByRole('heading', '선택한 약 (1/5)')).toBeVisible();

  await screen.getByLabel('검색어').fill('판콜');
  await screen.getByRole('button', '검색').tap();
  await screen.getByRole('link', `${PANKOL} 선택`).tap();
  await screen.getByRole('button', '선택한 약 펼치기, 2개 선택됨').tap();
  await expect(screen.getByRole('heading', '선택한 약 (2/5)')).toBeVisible();

  await screen.getByRole('link', '선택한 약 비교하기 →').tap();
  await screen.getByRole('button', '검사하기').tap();
  await expect(screen.getByText('아세트아미노펜', { exact: true })).toBeVisible();

  await screen.getByRole('link', '약 추가·변경').tap();
  await screen.getByRole('button', '선택한 약 펼치기, 2개 선택됨').tap();
  await screen.getByRole('link', `${PANKOL} 제거`).tap();
  await expect(screen.getByRole('heading', '선택한 약 (1/5)')).toBeVisible();
});
