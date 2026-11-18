import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

test('검색에서 사진 분류와 약 비교로 이동하고 돌아온다', async ({ app, screen, browser }) => {
  await app.open('/');
  await expect(screen.getByRole('heading', '약 검색')).toBeVisible();
  await screen.getByRole('link', '사진 분류').tap();
  await expect(browser).toHaveURL('/photo');
  await expect(screen.getByRole('heading', '피부 증상 후보와 관련 약 정보')).toBeVisible();
  await screen.getByRole('link', '약 비교').tap();
  await expect(browser).toHaveURL('/compare');
  await expect(screen.getByRole('heading', '병용금기 확인')).toBeVisible();
  await expect(screen.getByRole('heading', '동일성분 중복 확인')).toBeVisible();
  await screen.getByRole('link', '약 검색').tap();
  await expect(browser).toHaveURL('/');
  await expect(screen.getByRole('heading', '약 검색')).toBeVisible();
});
