import { expect, test } from '@playwright/test'

test('ask, inspect evidence, recover from a request failure and clear history', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: '年假需要提前多久申请？' }).click()
  await page.getByRole('textbox', { name: '输入问题' }).press('Enter')
  await expect(page.locator('.answer')).toContainText('3 个工作日')
  const citation = page.locator('details').first()
  await citation.locator('summary').click()
  await expect(citation.locator('.excerpt')).toContainText('3 个工作日')
  await citation.locator('summary').click()
  await expect(citation.locator('.excerpt')).toBeHidden()
  await page.route('**/api/sessions/*/stream', route => route.abort(), { times: 1 })
  await page.getByRole('textbox', { name: '输入问题' }).fill('公司班车每天几点发车？')
  await page.getByRole('button', { name: '发送问题' }).click()
  await expect(page.getByRole('alert')).toContainText('无法连接')
  await page.getByRole('button', { name: '重试' }).click()
  await expect(page.getByText('证据不足', { exact: true })).toBeVisible()
  await page.getByRole('link', { name: '运行状态' }).click()
  await expect(page.getByText('运行正常', { exact: true })).toBeVisible()
  await expect(page.getByText(/使用原文摘录/)).toBeVisible()
  await page.getByRole('link', { name: '知识问答' }).click()
  await expect(page.locator('.question')).toHaveCount(3)
  await page.getByRole('button', { name: '新建会话' }).last().click()
  await expect(page.locator('.question')).toHaveCount(0)
})

test('upload, rebuild and compare retrieval without invoking ask', async ({ page }) => {
  await page.goto('/#/library')
  await page.getByLabel('选择文档').setInputFiles({ name: 'unsupported.csv', mimeType: 'text/csv',
    buffer: Buffer.from('invalid format') })
  await page.getByRole('button', { name: '导入文档' }).click()
  await expect(page.locator('.notice[role="status"]')).toContainText('仅支持')
  const filename = 'vue-check-' + Date.now() + '.txt'
  await page.getByLabel('选择文档').setInputFiles({ name: filename, mimeType: 'text/plain',
    buffer: Buffer.from('紫藤设备巡检值班室位于七号楼。') })
  await page.route('**/api/documents/import', async route => {
    await new Promise(resolve => setTimeout(resolve, 400))
    await route.continue()
  }, { times: 1 })
  await page.getByRole('button', { name: '导入文档' }).click()
  await expect(page.getByRole('progressbar')).toBeVisible()
  await expect(page.getByText(filename, { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '重建索引' }).click()
  await expect(page.getByText(/索引已更新/)).toBeVisible()
  await page.getByRole('link', { name: '检索测试' }).click()
  await page.getByLabel('查询内容').fill('紫藤设备巡检值班室位于哪里？')
  await page.getByLabel('Top-K').fill('1')
  await page.getByRole('button', { name: '运行测试' }).click()
  await expect(page.locator('summary').first()).toContainText('vue-check-')
  await page.locator('summary').first().click()
  await expect(page.locator('.excerpt')).toContainText('七号楼')
  await page.getByLabel('最低分').fill('9')
  await page.getByRole('button', { name: '运行测试' }).click()
  await expect(page.getByRole('heading', { name: '上次结果' })).toBeVisible()
  await expect(page.getByText('低于阈值')).toBeVisible()
})

test('refresh health after a failed request', async ({ page }) => {
  await page.route('**/api/health', route => route.abort(), { times: 1 })
  await page.goto('/#/system')
  await expect(page.getByRole('alert')).toContainText('无法连接')
  await page.getByRole('button', { name: '刷新状态' }).click()
  await expect(page.getByText('运行正常', { exact: true })).toBeVisible()
})

test('session history persists, loads and deletes with confirmation', async ({ page, request }) => {
  await page.goto('/#/chat')
  await page.getByRole('button', { name: '新建会话' }).first().click()
  await page.getByRole('textbox', { name: '输入问题' }).fill('年假需要提前多久申请？')
  await page.getByRole('button', { name: '发送问题' }).click()
  await expect(page.locator('.turn .answer')).toContainText('3 个工作日')
  const session = (await (await request.get('/api/sessions')).json()).sessions[0]
  expect(session.title).toContain('年假')
  const stored = await (await request.get('/api/sessions/' + session.id)).json()
  expect(stored.turns[0].state).toBe('completed')
  expect(stored.turns[0].result.citations.length).toBeGreaterThan(0)
  await page.reload()
  await expect(page.locator('.turn .answer')).toContainText('3 个工作日')
  await page.getByRole('link', { name: '知识库' }).click()
  await page.goBack()
  await expect(page.locator('.turn .answer')).toContainText('3 个工作日')
  await page.getByRole('button', { name: '删除会话' }).first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: '取消' }).click()
  expect((await request.get('/api/sessions/' + session.id)).status()).toBe(200)
  await page.getByRole('button', { name: '删除会话' }).first().click()
  await page.getByRole('button', { name: '确认删除' }).click()
  await expect(page.locator('.turn')).toHaveCount(0)
  expect((await request.get('/api/sessions/' + session.id)).status()).toBe(404)
})

test('regeneration replaces one stored turn and preserves verified citations', async ({ page, request }) => {
  await page.goto('/#/chat')
  await page.getByRole('button', { name: '新建会话' }).first().click()
  await page.getByRole('textbox', { name: '输入问题' }).fill('年假需要提前多久申请？')
  await page.getByRole('button', { name: '发送问题' }).click()
  await expect(page.locator('.turn .answer')).toContainText('3 个工作日')
  const session = (await (await request.get('/api/sessions')).json()).sessions[0]
  const before = await (await request.get('/api/sessions/' + session.id)).json()
  await page.getByRole('button', { name: '重新生成' }).click()
  await expect(page.locator('.turn .answer')).toContainText('3 个工作日')
  await expect(page.getByRole('button', { name: '重新生成' })).toBeVisible()
  const after = await (await request.get('/api/sessions/' + session.id)).json()
  expect(after.turns).toHaveLength(1)
  expect(after.turns[0].id).not.toBe(before.turns[0].id)
  expect(after.turns[0].state).toBe('completed')
  expect(after.turns[0].result.citations.length).toBeGreaterThan(0)
  expect(after.turns[0].result.citations.every((citation: { citation_id: string }) =>
    after.turns[0].result.sources.some((source: { chunk_uid: string }) => source.chunk_uid === citation.citation_id))).toBeTruthy()
})

test('empty input, oversized input and missing records are rejected', async ({ page, request }) => {
  await page.goto('/#/chat')
  await page.getByRole('textbox', { name: '输入问题' }).fill('   ')
  await expect(page.getByRole('button', { name: '发送问题' })).toBeDisabled()
  expect((await request.post('/api/ask', { data: { question: '' } })).status()).toBe(422)
  expect((await request.post('/api/ask', { data: { question: '长'.repeat(2001) } })).status()).toBe(422)
  expect((await request.post('/api/retrieval', { data: { question: '检查', top_k: 11 } })).status()).toBe(422)
  expect((await request.get('/api/documents/does-not-exist')).status()).toBe(404)
  expect((await request.get('/api/sessions/does-not-exist')).status()).toBe(404)
})

for (const width of [320, 390, 768, 1440]) {
  test('four routes fit at ' + width + ' px', async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    const errors: string[] = []
    page.on('pageerror', error => errors.push(error.message))
    await page.goto('/')
    for (const label of ['知识问答', '知识库', '检索测试', '运行状态']) {
      await page.getByRole('link', { name: label, exact: true }).click()
      await expect(page.getByRole('heading', { name: label, exact: true })).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    }
    expect(errors).toEqual([])
  })
}
