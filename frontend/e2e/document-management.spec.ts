import { expect, test } from '@playwright/test'
import { fileURLToPath } from 'node:url'
import { readFile } from 'node:fs/promises'

test('document create view edit version and delete persist across reload', async ({ page, request }) => {
  const name = `e2e-document-${Date.now()}.md`
  await page.goto('/#/library')
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/markdown', buffer: Buffer.from('# E2E 文档\n版本一：位于青云楼。') })
  await page.getByRole('button', { name: '导入文档' }).click()
  await expect(page.getByRole('button', { name })).toBeVisible()
  await page.getByRole('button', { name: '重建索引' }).click()
  await page.getByRole('button', { name }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()
  await expect(page.locator('.markdown').getByText('版本一：位于青云楼。', { exact: true })).toBeVisible()
  await expect(page.getByText('v1').first()).toBeVisible()
  await page.getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('文档内容').fill('# E2E 文档\n版本二：位于紫云楼。')
  await page.getByRole('button', { name: '保存并重新索引' }).click()
  await expect(page.locator('.markdown').getByText('版本二：位于紫云楼。', { exact: true })).toBeVisible()
  await expect(page.getByText('v2').first()).toBeVisible()
  await page.reload()
  await expect(page.locator('.markdown').getByText('版本二：位于紫云楼。', { exact: true })).toBeVisible()
  page.once('dialog', dialog => dialog.accept())
  await page.getByRole('button', { name: '恢复此版本' }).click()
  await expect(page.locator('.markdown').getByText('版本一：位于青云楼。', { exact: true })).toBeVisible()
  await expect(page.getByText('v3').first()).toBeVisible()
  const detailUrl = page.url()
  const id = detailUrl.split('/').pop()!
  const retrieval = await request.post('/api/retrieval', { data: { question: '青云楼', top_k: 5 } })
  expect(retrieval.ok()).toBeTruthy()
  expect((await retrieval.json()).sources.some((item: { excerpt: string }) => item.excerpt.includes('青云楼'))).toBeTruthy()
  await page.getByRole('button', { name: '删除', exact: true }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: '取消' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByRole('button', { name: '删除', exact: true }).click()
  await page.getByRole('button', { name: '确认删除' }).click()
  await expect(page.getByRole('button', { name })).toHaveCount(0)
  expect((await request.get('/api/documents/' + id)).status()).toBe(404)
  const afterDeletion = await (await request.post('/api/retrieval', { data: { question: '青云楼', top_k: 5 } })).json()
  expect(afterDeletion.sources.some((item: { path: string }) => item.path === name)).toBeFalsy()
})

test('document unsaved warning and malicious markdown remain inert', async ({ page }) => {
  const name = `e2e-xss-${Date.now()}.md`
  await page.goto('/#/library')
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/markdown', buffer: Buffer.from('# 安全预览\n<script>window.__xss = true</script>') })
  await page.getByRole('button', { name: '导入文档' }).click()
  await page.getByRole('button', { name }).click()
  await expect(page.locator('.markdown script')).toHaveCount(0)
  expect(await page.evaluate(() => (window as any).__xss)).toBeUndefined()
  await page.getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('文档内容').fill('# 未保存内容')
  page.once('dialog', async dialog => { expect(dialog.type()).toBe('confirm'); await dialog.dismiss() })
  await page.getByRole('button', { name: '返回知识库' }).click()
  await expect(page.getByLabel('文档内容')).toHaveValue('# 未保存内容')
})

test('duplicate upload, stale update and missing document return real API errors', async ({ page, request }) => {
  const name = `e2e-conflict-${Date.now()}.txt`
  await page.goto('/#/library')
  const data = Buffer.from('唯一文本：蓝松楼。')
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/plain', buffer: data })
  await page.getByRole('button', { name: '导入文档' }).click()
  await expect(page.getByRole('button', { name })).toBeVisible()
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/plain', buffer: data })
  await page.getByRole('button', { name: '导入文档' }).click()
  await expect(page.getByRole('status')).toContainText('同名')
  await page.getByRole('button', { name }).click()
  const id = page.url().split('/').pop()!
  const initial = await (await request.get('/api/documents/' + id)).json()
  expect(initial.content).toBe('唯一文本：蓝松楼。')
  const saved = await request.put('/api/documents/' + id, { data: { content: '唯一文本：紫松楼。', expected_version: initial.version } })
  expect(saved.status()).toBe(200)
  const stale = await request.put('/api/documents/' + id, { data: { content: '旧请求修改。', expected_version: initial.version } })
  expect(stale.status()).toBe(409)
  const missing = await request.get('/api/documents/not-existing')
  expect(missing.status()).toBe(404)
  const current = await (await request.get('/api/documents/' + id)).json()
  expect(current.content).toBe('唯一文本：紫松楼。')
  expect(current.version).toBe(initial.version + 1)
})

test('save failure retains editor text and retry succeeds', async ({ page }) => {
  const name = `e2e-retry-${Date.now()}.md`
  await page.goto('/#/library')
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/markdown', buffer: Buffer.from('# 初始内容') })
  await page.getByRole('button', { name: '导入文档' }).click()
  await page.getByRole('button', { name }).click()
  await page.getByRole('button', { name: '编辑' }).click()
  await page.getByLabel('文档内容').fill('# 保留的新内容')
  await page.route('**/api/documents/*', route => route.request().method() === 'PUT' ? route.abort() : route.continue(), { times: 1 })
  await page.getByRole('button', { name: '保存并重新索引' }).click()
  await expect(page.getByRole('alert')).toContainText('无法连接')
  await expect(page.getByLabel('文档内容')).toHaveValue('# 保留的新内容')
  await page.getByRole('button', { name: '保存并重新索引' }).click()
  await expect(page.locator('.markdown').getByRole('heading', { name: '保留的新内容' })).toBeVisible()
})

test('upload new text version from detail and verify persisted index', async ({ page, request }) => {
  const name = `e2e-version-${Date.now()}.txt`
  await page.goto('/#/library')
  await page.getByLabel('选择文档').setInputFiles({ name, mimeType: 'text/plain', buffer: Buffer.from('第一版：雪松楼。') })
  await page.getByRole('button', { name: '导入文档' }).click()
  await page.getByRole('button', { name }).click()
  const id = page.url().split('/').pop()!
  await page.locator('#new-version').setInputFiles({ name, mimeType: 'text/plain', buffer: Buffer.from('第二版：白桦楼。') })
  await expect(page.locator('.text-preview').getByText('第二版：白桦楼。')).toBeVisible()
  const versions = await (await request.get(`/api/documents/${id}/versions`)).json()
  expect(versions.versions.map((item: { version: number }) => item.version)).toEqual([2, 1])
  const detail = await (await request.get(`/api/documents/${id}`)).json()
  expect(detail.index_status).toBe('indexed')
  expect(detail.chunks.some((item: { text: string }) => item.text.includes('白桦楼'))).toBeTruthy()
  expect(detail.chunks.some((item: { text: string }) => item.text.includes('雪松楼'))).toBeFalsy()
})

test('PDF original page and DOCX parsed text are previewed from uploaded files', async ({ page, request }) => {
  await page.goto('/#/library')
  for (const type of ['pdf', 'docx']) {
    const source = fileURLToPath(new URL(`./fixtures/preview.${type}`, import.meta.url))
    const name = `e2e-preview-${Date.now()}-${type}.${type}`
    await page.getByLabel('选择文档').setInputFiles({ name, mimeType: type === 'pdf' ? 'application/pdf' : 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', buffer: await readFile(source) })
    await page.getByRole('button', { name: '导入文档' }).click()
    await page.getByRole('button', { name }).click()
    const id = page.url().split('/').pop()!
    if (type === 'pdf') {
      await expect(page.getByRole('link', { name: '查看 PDF 原件' })).toBeVisible()
      await expect(page.getByTitle('PDF 页面预览')).toBeVisible()
      await expect(page.getByRole('alert')).toContainText('扫描版 PDF')
      const preview = await request.get(`/api/documents/${id}/preview`)
      expect(preview.status()).toBe(200)
      expect(preview.headers()['content-type']).toContain('application/pdf')
      expect((await preview.body()).subarray(0, 4).toString()).toBe('%PDF')
    } else {
      await expect(page.locator('.text-preview')).toContainText('Preview DOCX content.')
      const detail = await (await request.get(`/api/documents/${id}`)).json()
      expect(detail.content).toContain('Preview DOCX content.')
    }
    await page.getByRole('button', { name: '返回知识库' }).click()
  }
})
