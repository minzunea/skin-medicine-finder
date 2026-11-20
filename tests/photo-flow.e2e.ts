import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

test('사진 결과와 상세 화면 사이에서 선택한 약을 유지한다', async ({ app, screen }) => {
  await app.open('/?item_seq=202106092');
  await screen.getByRole('link', '사진 분류').tap();
  await screen.getByLabel('사진 찍기 / 선택하기').setInputFiles('tests/skin-fixture.png');
  await expect(screen.getByRole('heading', '관련 약 검색 결과')).toBeVisible();
  await screen.getByRole('link', '후시딘연고(퓨시드산나트륨) 상세 보기').tap();
  await screen.getByRole('button', '선택한 약 펼치기, 1개 선택됨').tap();
  await screen.getByRole('button', /이 약을 선택/).tap();
  await screen.getByRole('link', '← 다른 약을 살펴보기').tap();
  await screen.getByRole('link', '후시딘연고(퓨시드산나트륨) 상세 보기').tap();
  await screen.getByRole('button', '선택한 약 펼치기, 2개 선택됨').tap();
  await expect(screen.getByRole('heading', '선택한 약 (2/5)')).toBeVisible();
  await screen.getByRole('link', '선택한 약 비교하기 →').tap();
  await expect(screen.getByText('타이레놀정500밀리그람(아세트아미노펜)', { exact: true })).toBeVisible();
  await expect(screen.getByText('후시딘연고(퓨시드산나트륨)', { exact: true })).toBeVisible();
  await screen.getByRole('link', '사진 분류').tap();
  await screen.getByRole('link', '약 검색').tap();
  await screen.getByRole('button', '선택한 약 펼치기, 2개 선택됨').tap();
  await expect(screen.getByRole('heading', '선택한 약 (2/5)')).toBeVisible();
});
