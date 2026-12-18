import { expect, test } from '@playwright/test'

test('stop button cancels model SSE and persists interrupted turn only', async ({ page, request }) => {
  await page.goto('/#/chat')
  await page.getByRole('button', { name: '新建会话' }).first().click()
  await page.getByRole('textbox', { name: '输入问题' }).fill('年假需要提前多久申请？')
  await page.getByRole('button', { name: '发送问题' }).click()

  const partial = page.locator('.turn .answer')
  await expect(partial).not.toBeEmpty()
  const partialAtStop = await partial.textContent()
  await page.getByRole('button', { name: '停止生成' }).click()
  await expect(page.getByRole('status').filter({ hasText: '生成已中断' })).toBeVisible()
  await expect(page.getByRole('button', { name: '停止生成' })).toHaveCount(0)

  const sessions = (await (await request.get('/api/sessions')).json()).sessions
  const stored = await (await request.get('/api/sessions/' + sessions[0].id)).json()
  expect(stored.turns).toHaveLength(1)
  expect(stored.turns[0].state).toBe('interrupted')
  expect(stored.turns[0].result).toBeNull()
  expect(stored.turns[0].question).toBe('年假需要提前多久申请？')
  expect(partialAtStop).toBeTruthy()
  const repeatedStop = await request.post(`/api/sessions/${sessions[0].id}/turns/${stored.turns[0].id}/stop`)
  expect(repeatedStop.status()).toBe(200)
  expect((await repeatedStop.json()).interrupted).toBeFalsy()
  const afterRepeatedStop = await (await request.get('/api/sessions/' + sessions[0].id)).json()
  expect(afterRepeatedStop.turns).toHaveLength(1)
  expect(afterRepeatedStop.turns[0].state).toBe('interrupted')

  await expect.poll(async () => (await (await request.get('/__test/status')).json()).cancelled)
    .toBeGreaterThan(0)
})
