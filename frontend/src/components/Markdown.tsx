import 'katex/dist/katex.min.css'
import ReactMarkdown from 'react-markdown'
import rehypeKatex from 'rehype-katex'
import remarkMath from 'remark-math'

// [w03-01 p.10] or [w03-01 p.10-11] → clickable citation
const CITE_RE = /\[([\w.-]{1,24}) p\.(\d+)(?:[–-]\d+)?\]/g

function linkCitations(text: string): string {
  return text.replace(CITE_RE, (_m, short: string, page: string) => {
    return `[${short} p.${page}](#cite/${encodeURIComponent(short)}/${page})`
  })
}

export function Markdown({ text, onCite }: { text: string; onCite?: (shortName: string, page: number) => void }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkMath]}
        rehypePlugins={[rehypeKatex]}
        components={{
          a({ href, children }) {
            if (href?.startsWith('#cite/')) {
              const [, short, page] = href.split('/')
              return (
                <button
                  type="button"
                  className="cite"
                  onClick={() => onCite?.(decodeURIComponent(short), Number(page))}
                  title="Open slide"
                >
                  {children}
                </button>
              )
            }
            return (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            )
          },
        }}
      >
        {linkCitations(text)}
      </ReactMarkdown>
    </div>
  )
}
