import { Children, isValidElement, type ReactElement, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Blockquote } from "@astryxdesign/core/Blockquote";
import { Code } from "@astryxdesign/core/Code";
import { CodeBlock } from "@astryxdesign/core/CodeBlock";
import { Divider } from "@astryxdesign/core/Divider";
import { Heading } from "@astryxdesign/core/Heading";
import { Link } from "@astryxdesign/core/Link";
import { List, ListItem } from "@astryxdesign/core/List";
import { Table, TableBody, TableCell, TableHeader, TableHeaderCell, TableRow } from "@astryxdesign/core/Table";
import { Text } from "@astryxdesign/core/Text";
import { VStack } from "@astryxdesign/core/VStack";

/** Текст блока кода из `<pre><code class="language-x">…</code></pre>`. */
function codeOf(children: ReactNode): { code: string; language: string } {
  const child = Children.toArray(children)[0];
  if (!isValidElement(child)) return { code: String(child ?? ""), language: "plaintext" };
  const props = (child as ReactElement<{ className?: string; children?: ReactNode }>).props;
  const language = props.className?.match(/language-([\w-]+)/)?.[1] ?? "plaintext";
  return { code: String(Children.toArray(props.children).join("")).replace(/\n$/, ""), language };
}

// Заголовки в тексте брифа и отчёта идут под заголовками страницы, поэтому уровни сдвинуты вниз.
const COMPONENTS: Components = {
  h1: ({ children }) => <Heading level={4}>{children}</Heading>,
  h2: ({ children }) => <Heading level={4}>{children}</Heading>,
  h3: ({ children }) => <Heading level={5}>{children}</Heading>,
  h4: ({ children }) => <Heading level={6}>{children}</Heading>,
  h5: ({ children }) => <Heading level={6}>{children}</Heading>,
  h6: ({ children }) => <Heading level={6}>{children}</Heading>,
  p: ({ children }) => (
    <Text as="p" display="block">
      {children}
    </Text>
  ),
  a: ({ href, children }) => <Link href={href}>{children}</Link>,
  code: ({ children }) => <Code>{children}</Code>,
  pre: ({ children }) => {
    const { code, language } = codeOf(children);
    return <CodeBlock code={code} language={language} hasLanguageLabel={false} width="100%" isWrapped />;
  },
  ul: ({ children }) => <List listStyle="disc">{children}</List>,
  ol: ({ children, start }) => (
    <List listStyle="decimal" start={start}>
      {children}
    </List>
  ),
  li: ({ children }) => <ListItem label={children} />,
  blockquote: ({ children }) => <Blockquote>{children}</Blockquote>,
  hr: () => <Divider />,
  table: ({ children }) => <Table density="compact">{children}</Table>,
  thead: ({ children }) => <TableHeader>{children}</TableHeader>,
  tbody: ({ children }) => <TableBody>{children}</TableBody>,
  tr: ({ children }) => <TableRow>{children}</TableRow>,
  th: ({ children }) => <TableHeaderCell>{children}</TableHeaderCell>,
  td: ({ children }) => <TableCell>{children}</TableCell>,
  img: ({ alt }) => <Text color="secondary">{alt}</Text>,
};

/** Markdown без встроенного HTML: теги из текста не исполняются и не показываются. */
export function Markdown({ text }: { text: string | null | undefined }) {
  if (!text) return null;
  return (
    <VStack gap={2}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={COMPONENTS}>
        {text}
      </ReactMarkdown>
    </VStack>
  );
}
