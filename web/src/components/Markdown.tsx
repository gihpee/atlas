import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

/** Markdown без встроенного HTML: теги из текста не исполняются и не показываются. */
export function Markdown({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <div className="markdown">
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml>
        {text}
      </ReactMarkdown>
    </div>
  );
}
