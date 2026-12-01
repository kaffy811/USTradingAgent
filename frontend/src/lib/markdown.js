import { Marked } from 'marked'
import DOMPurify from 'dompurify'
export function safeURL(value) {
  try {
    const url = new URL(value)
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : null
  } catch { return null }
}
// Disable raw HTML at the parser, before applying the HTML allowlist.
const parser = new Marked({ renderer: { html: () => '' } })
export function renderMarkdown(text) {
  const clean = DOMPurify.sanitize(parser.parse(typeof text === 'string' ? text : ''), {
    ALLOWED_TAGS: ['p', 'br', 'strong', 'em', 'del', 'ul', 'ol', 'li', 'blockquote', 'code', 'pre', 'h2', 'h3', 'h4', 'hr', 'a', 'table', 'thead', 'tbody', 'tr', 'th', 'td'],
    ALLOWED_ATTR: ['href', 'title'], ALLOW_DATA_ATTR: false, ALLOW_ARIA_ATTR: false,
  })
  const template = document.createElement('template'); template.innerHTML = clean
  for (const link of template.content.querySelectorAll('a')) {
    const url = safeURL(link.getAttribute('href'))
    if (!url) link.replaceWith(...link.childNodes)
    else { link.href = url; link.target = '_blank'; link.rel = 'noopener noreferrer' }
  }
  return template.innerHTML
}
