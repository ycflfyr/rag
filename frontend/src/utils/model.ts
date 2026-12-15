import type { Answer } from '../types/api'

const errors: Record<string, string> = {
  authentication: '认证失败', rate_limit: '请求受限', timeout: '调用超时',
  upstream_error: '上游服务异常', network: '模型连接中断', invalid_request: '模型请求无效',
  invalid_response: '模型响应格式异常', incomplete_response: '模型响应不完整',
  invalid_citation: '模型引用校验失败', configuration: '模型配置无效',
}
export function modelError(code: string) { return errors[code] ?? '模型调用失败' }

export function answerMode(answer: Answer) {
  if (answer.model_error) return modelError(answer.model_error) + ' · 原文摘录'
  if (answer.answer_status === 'model_not_configured') return '模型未配置 · 原文摘录'
  return { llm: '模型回答', extractive: '原文摘录', fallback: '模型暂不可用 · 原文摘录',
    refusal: '证据不足' }[answer.generation_mode]
}
